import datetime

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response

from apps.core.exceptions import ErrorConflicto
from apps.core.permissions import EsPmoOAdminOSoloLectura
from apps.core.roles import codigos_roles_de
from apps.core.views import ViewSetBase

from .catalogo import generar_catalog_info
from .documentacion import (
    lista_de_verificacion,
    marcar_revisado,
    nueva_version_documento,
)
from .excel import excel_de_historia
from .filters import (
    FiltroAcceso,
    FiltroCliente,
    FiltroContactoProducto,
    FiltroDocumentoProducto,
    FiltroInstalacion,
    FiltroProducto,
    FiltroProductoCliente,
    FiltroRepositorio,
    FiltroVersionProducto,
)
from .historia import historia_horas
from .models import (
    Acceso,
    Cliente,
    ContactoProducto,
    DocumentoProducto,
    Instalacion,
    Producto,
    ProductoCliente,
    Repositorio,
    VersionProducto,
)
from .pdf import generar_pdf_hoja_de_vida
from .plantillas import PLANTILLAS, generar_plantilla, tiene_plantilla
from .serializers import (
    AccesoSerializer,
    ClienteSerializer,
    ContactoProductoSerializer,
    DocumentoProductoSerializer,
    InstalacionSerializer,
    NuevaVersionDocumentoSerializer,
    ProductoClienteSerializer,
    ProductoSerializer,
    RepositorioSerializer,
    VersionProductoSerializer,
)
from .services import (
    alertas_de_acceso,
    alinear_proyectos_con_ciclo_vida,
    crear_producto,
    crear_productos_desde_proyectos,
    productos_con_documentacion_incompleta,
    proyectos_candidatos_a_producto,
    sincronizar_version_actual,
)


class ProductoViewSet(ViewSetBase):
    queryset = Producto.objects.select_related("area", "propietario", "lider_tecnico")
    serializer_lectura_class = ProductoSerializer
    serializer_escritura_class = ProductoSerializer
    permission_classes = [EsPmoOAdminOSoloLectura]
    filterset_class = FiltroProducto
    search_fields = ["codigo", "nombre", "descripcion"]
    ordering_fields = ["codigo", "nombre", "ciclo_vida", "criticidad", "fecha_produccion"]

    def perform_create(self, serializer):
        serializer.instance = crear_producto(**serializer.validated_data)

    def perform_destroy(self, instance):
        enlazados = instance.proyectos.filter(activo=True).count()
        if enlazados:
            raise ErrorConflicto(
                f"No se puede eliminar «{instance.nombre}»: tiene {enlazados} proyecto(s) "
                "asociado(s). Asocie esos proyectos a otro producto primero."
            )
        super().perform_destroy(instance)

    def perform_update(self, serializer):
        ciclo_anterior = serializer.instance.ciclo_vida
        super().perform_update(serializer)
        if serializer.instance.ciclo_vida != ciclo_anterior:
            alinear_proyectos_con_ciclo_vida(serializer.instance)

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.query_params.get("documentacion_incompleta") in ("true", "1"):
            queryset = queryset.filter(id__in=productos_con_documentacion_incompleta())
        return queryset

    def _solo_admin_o_pmo(self, request):
        if not (codigos_roles_de(request.user) & {"ADMIN", "PMO"}):
            raise PermissionDenied("Solo ADMIN y PMO.")

    @extend_schema(
        summary="Cifras de las hojas de vida",
        description="Productos en producción o soporte, cuántos tienen documentación obligatoria "
        "incompleta y cuántos proyectos en producción o soporte aún no tienen producto.",
        responses={200: {"type": "object"}},
    )
    @action(detail=False, methods=["get"])
    def resumen(self, request):
        en_operacion = Producto.objects.filter(
            activo=True, ciclo_vida__in=["PRODUCCION", "SOPORTE"]
        ).count()
        incompletos = len(productos_con_documentacion_incompleta())
        return Response(
            {
                "en_operacion": en_operacion,
                "documentacion_incompleta": incompletos,
                "proyectos_sin_producto": proyectos_candidatos_a_producto().count(),
            }
        )

    @extend_schema(
        summary="Proyectos que ya viven en producción o soporte y no tienen producto",
        parameters=[OpenApiParameter("incluir_cerrados", bool, required=False)],
        responses={200: {"type": "object"}},
    )
    @action(detail=False, methods=["get"], url_path="candidatos-desde-proyectos")
    def candidatos_desde_proyectos(self, request):
        self._solo_admin_o_pmo(request)
        incluir = request.query_params.get("incluir_cerrados") in ("true", "1")
        return Response(
            [
                {
                    "id": str(p.id),
                    "codigo": p.codigo,
                    "nombre": p.nombre,
                    "estado": p.estado,
                    "gerente_nombre": p.gerente.nombre_completo if p.gerente else None,
                }
                for p in proyectos_candidatos_a_producto(incluir)
            ]
        )

    @extend_schema(
        summary="Crea el producto de varios proyectos de una vez",
        description='Cuerpo: `{"proyectos": [id, ...]}`. Cada producto nace con los datos de '
        "su proyecto para que se revise y complete después. Los proyectos que ya tienen producto "
        "se omiten.",
        responses={200: {"type": "object"}},
    )
    @action(detail=False, methods=["post"], url_path="crear-desde-proyectos")
    def crear_desde_proyectos(self, request):
        from apps.proyectos.models import Proyecto

        self._solo_admin_o_pmo(request)
        ids = request.data.get("proyectos")
        if not isinstance(ids, list) or not ids:
            raise ValidationError({"proyectos": ["Indique los proyectos a convertir en producto."]})
        creados, omitidos = crear_productos_desde_proyectos(
            Proyecto.objects.filter(pk__in=ids, activo=True).order_by("codigo")
        )
        return Response({"creados": creados, "omitidos": omitidos})

    def _historia(self, request):
        con_costos = bool(codigos_roles_de(request.user) & {"ADMIN", "PMO"})
        return historia_horas(self.get_object(), con_costos=con_costos)

    @extend_schema(
        summary="Historia de horas del producto",
        description="Horas aprobadas de todos los proyectos del producto, por mes, proyecto, "
        "persona y perfil. Construcción y mantenimiento se separan por la fecha de puesta en "
        "producción. Los valores en dinero solo se incluyen para ADMIN y PMO.",
        responses={200: {"type": "object"}},
    )
    @action(detail=True, methods=["get"], url_path="historia-horas")
    def historia_horas_action(self, request, pk=None):
        return Response(self._historia(request))

    @extend_schema(
        summary="Lista de verificación de la documentación del producto",
        description="Por cada tipo de documento: si es obligatorio, recomendado u opcional, qué "
        "documentos vigentes hay, y la completitud (solo cuentan los obligatorios).",
        responses={200: {"type": "object"}},
    )
    @action(detail=True, methods=["get"])
    def documentacion(self, request, pk=None):
        return Response(lista_de_verificacion(self.get_object()))

    @extend_schema(
        summary="Descarga la plantilla de un tipo de documento, con los datos del producto",
        responses={(200, "text/markdown"): bytes},
    )
    @action(detail=True, methods=["get"], url_path=r"plantillas-documento/(?P<tipo>[A-Z_]+)")
    def plantilla_documento(self, request, pk=None, tipo=None):
        if tipo not in PLANTILLAS or not tiene_plantilla(tipo):
            raise NotFound("Ese tipo de documento no tiene plantilla.")
        nombre, texto = generar_plantilla(tipo, self.get_object(), datetime.date.today())
        respuesta = HttpResponse(texto, content_type="text/markdown; charset=utf-8")
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        return respuesta

    @extend_schema(
        summary="Hoja de vida del producto en PDF",
        description="Datos, proyectos, historia de horas, clientes, repositorios, versiones, "
        "instalaciones, contactos y documentación. El dinero solo lo incluye para ADMIN y PMO, "
        "y los "
        "accesos (dónde vive cada clave) solo para quien puede verlos. Nunca lleva claves.",
        responses={(200, "application/pdf"): bytes},
    )
    @action(detail=True, methods=["get"], url_path="hoja-de-vida/exportar")
    def exportar_hoja_de_vida(self, request, pk=None):
        producto = self.get_object()
        codigos = codigos_roles_de(request.user)
        privilegiado = bool(codigos & {"ADMIN", "PMO"})
        contenido = generar_pdf_hoja_de_vida(
            producto,
            con_costos=privilegiado,
            con_accesos=privilegiado or _es_responsable(request.user, producto),
        )
        respuesta = HttpResponse(contenido, content_type="application/pdf")
        respuesta["Content-Disposition"] = (
            f'attachment; filename="hoja-de-vida-{producto.codigo}.pdf"'
        )
        return respuesta

    @extend_schema(
        summary="catalog-info.yaml del producto (formato de Backstage)",
        responses={(200, "text/yaml"): bytes},
    )
    @action(detail=True, methods=["get"], url_path="catalog-info")
    def catalog_info(self, request, pk=None):
        producto = self.get_object()
        respuesta = HttpResponse(
            generar_catalog_info(producto), content_type="text/yaml; charset=utf-8"
        )
        respuesta["Content-Disposition"] = 'attachment; filename="catalog-info.yaml"'
        return respuesta

    @extend_schema(
        summary="Exporta a Excel la historia de horas del producto",
        responses={(200, "application/octet-stream"): bytes},
    )
    @action(detail=True, methods=["get"], url_path="historia-horas/exportar")
    def exportar_historia_horas(self, request, pk=None):
        datos = self._historia(request)
        respuesta = HttpResponse(
            excel_de_historia(datos),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        codigo = datos["producto"]["codigo"]
        respuesta["Content-Disposition"] = f'attachment; filename="historia-horas-{codigo}.xlsx"'
        return respuesta


class ClienteViewSet(ViewSetBase):
    queryset = Cliente.objects.prefetch_related("productos__producto")
    serializer_lectura_class = ClienteSerializer
    serializer_escritura_class = ClienteSerializer
    permission_classes = [EsPmoOAdminOSoloLectura]
    filterset_class = FiltroCliente
    search_fields = ["nombre", "nit", "sector", "productos__alias"]
    ordering_fields = ["nombre", "sector"]

    def perform_destroy(self, instance):
        usados = instance.productos.filter(activo=True, producto__activo=True).count()
        if usados:
            raise ErrorConflicto(
                f"No se puede quitar a «{instance.nombre}»: usa {usados} producto(s). "
                "Quítelo primero de cada producto."
            )
        super().perform_destroy(instance)


class ProductoClienteViewSet(ViewSetBase):
    queryset = ProductoCliente.objects.select_related("producto", "cliente")
    serializer_lectura_class = ProductoClienteSerializer
    serializer_escritura_class = ProductoClienteSerializer
    permission_classes = [EsPmoOAdminOSoloLectura]
    filterset_class = FiltroProductoCliente
    ordering_fields = ["desde", "estado"]

    def _guardar(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError as exc:
            raise ValidationError(
                {"cliente": ["Ese cliente ya está asociado a este producto."]}
            ) from exc

    def perform_create(self, serializer):
        self._guardar(serializer)

    def perform_update(self, serializer):
        self._guardar(serializer)


class PermisoHijoDeProducto(BasePermission):
    """Leer: cualquier autenticado. Crear y editar: `ADMIN`, `PMO` y quien lidera o es dueño del
    producto. Borrar: `ADMIN` y `PMO`."""

    def _es_responsable(self, usuario, producto):
        return usuario.id in (producto.lider_tecnico_id, producto.propietario_id)

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        codigos = codigos_roles_de(request.user)
        if codigos & {"ADMIN", "PMO"}:
            return True
        if request.method == "DELETE":
            return False
        if getattr(view, "action", None) == "create":
            producto_id = request.data.get("producto")
            if not producto_id:
                return False
            producto = Producto.objects.filter(pk=producto_id).first()
            return producto is not None and self._es_responsable(request.user, producto)
        return True

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if codigos_roles_de(request.user) & {"ADMIN", "PMO"}:
            return True
        if request.method == "DELETE":
            return False
        return self._es_responsable(request.user, obj.producto)


class DocumentoProductoViewSet(ViewSetBase):
    queryset = DocumentoProducto.objects.select_related("producto", "revisado_por")
    serializer_lectura_class = DocumentoProductoSerializer
    serializer_escritura_class = DocumentoProductoSerializer
    permission_classes = [PermisoHijoDeProducto]
    filterset_class = FiltroDocumentoProducto
    ordering_fields = ["creado_en", "tipo"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.query_params.get("versiones") != "todas":
            queryset = queryset.filter(es_version_vigente=True)
        return queryset

    @extend_schema(
        summary="Sube una nueva versión del archivo",
        request=NuevaVersionDocumentoSerializer,
        responses=DocumentoProductoSerializer,
    )
    @action(detail=True, methods=["post"], url_path="nueva-version")
    def nueva_version(self, request, pk=None):
        documento = self.get_object()
        if not documento.archivo:
            raise ValidationError(
                {"archivo": ["Un documento con enlace no se versiona; edite el enlace."]}
            )
        serializer = NuevaVersionDocumentoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        nueva = nueva_version_documento(
            documento, serializer.validated_data["archivo"], request.user
        )
        return Response(
            DocumentoProductoSerializer(nueva, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(summary="Marca el documento como revisado hoy", request=None)
    @action(detail=True, methods=["post"], url_path="marcar-revisado")
    def marcar_revisado_action(self, request, pk=None):
        documento = marcar_revisado(self.get_object(), request.user)
        return Response(
            DocumentoProductoSerializer(documento, context=self.get_serializer_context()).data
        )

    @extend_schema(summary="Descarga el archivo del documento")
    @action(detail=True, methods=["get"])
    def descargar(self, request, pk=None):
        documento = self.get_object()
        if not documento.archivo:
            raise NotFound("Este documento es un enlace, no tiene archivo.")
        respuesta = FileResponse(
            documento.archivo.open("rb"),
            content_type=documento.mime or "application/octet-stream",
        )
        respuesta["Content-Disposition"] = f'attachment; filename="{documento.nombre_original}"'
        return respuesta


class RepositorioViewSet(ViewSetBase):
    queryset = Repositorio.objects.select_related("producto")
    serializer_lectura_class = RepositorioSerializer
    serializer_escritura_class = RepositorioSerializer
    permission_classes = [PermisoHijoDeProducto]
    filterset_class = FiltroRepositorio
    ordering_fields = ["nombre", "rol"]


class VersionProductoViewSet(ViewSetBase):
    queryset = VersionProducto.objects.select_related("producto", "proyecto")
    serializer_lectura_class = VersionProductoSerializer
    serializer_escritura_class = VersionProductoSerializer
    permission_classes = [PermisoHijoDeProducto]
    filterset_class = FiltroVersionProducto
    ordering_fields = ["fecha", "version"]

    def perform_create(self, serializer):
        super().perform_create(serializer)
        sincronizar_version_actual(serializer.instance.producto)

    def perform_update(self, serializer):
        super().perform_update(serializer)
        sincronizar_version_actual(serializer.instance.producto)

    def perform_destroy(self, instance):
        super().perform_destroy(instance)
        sincronizar_version_actual(instance.producto)


class InstalacionViewSet(ViewSetBase):
    queryset = Instalacion.objects.select_related("producto", "cliente", "responsable")
    serializer_lectura_class = InstalacionSerializer
    serializer_escritura_class = InstalacionSerializer
    permission_classes = [PermisoHijoDeProducto]
    filterset_class = FiltroInstalacion
    ordering_fields = ["ambiente", "fecha_ultimo_despliegue"]


class ContactoProductoViewSet(ViewSetBase):
    queryset = ContactoProducto.objects.select_related("producto")
    serializer_lectura_class = ContactoProductoSerializer
    serializer_escritura_class = ContactoProductoSerializer
    permission_classes = [PermisoHijoDeProducto]
    filterset_class = FiltroContactoProducto
    ordering_fields = ["orden", "rol"]


class PermisoAcceso(BasePermission):
    """Los accesos revelan cómo está montada la infraestructura y dónde están las claves: los ven y
    editan solo `ADMIN`, `PMO` y quien lidera o es dueño del producto. Borrar: `ADMIN` y `PMO`."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if codigos_roles_de(request.user) & {"ADMIN", "PMO"}:
            return True
        if request.method == "DELETE":
            return False
        if getattr(view, "action", None) == "create":
            instalacion = (
                Instalacion.objects.select_related("producto")
                .filter(pk=request.data.get("instalacion"))
                .first()
            )
            return instalacion is not None and _es_responsable(request.user, instalacion.producto)
        return True

    def has_object_permission(self, request, view, obj):
        if codigos_roles_de(request.user) & {"ADMIN", "PMO"}:
            return True
        if request.method == "DELETE":
            return False
        return _es_responsable(request.user, obj.instalacion.producto)


def _es_responsable(usuario, producto):
    return usuario.id in (producto.lider_tecnico_id, producto.propietario_id)


class AccesoViewSet(ViewSetBase):
    queryset = Acceso.objects.select_related(
        "instalacion", "instalacion__producto", "instalacion__cliente", "responsable"
    )
    serializer_lectura_class = AccesoSerializer
    serializer_escritura_class = AccesoSerializer
    permission_classes = [PermisoAcceso]
    filterset_class = FiltroAcceso
    ordering_fields = ["vence_en", "ultima_rotacion", "tipo"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if codigos_roles_de(self.request.user) & {"ADMIN", "PMO"}:
            return queryset
        usuario = self.request.user
        return queryset.filter(
            Q(instalacion__producto__lider_tecnico=usuario)
            | Q(instalacion__producto__propietario=usuario)
        )

    @extend_schema(
        summary="Accesos con alertas",
        description="Accesos vencidos, por vencer, sin rotar o sin responsable, agrupados por "
        "producto. Solo de los productos que el usuario puede ver.",
        responses={200: {"type": "object"}},
    )
    @action(detail=False, methods=["get"])
    def alertas(self, request):
        hoy = datetime.date.today()
        por_alerta = {}
        por_producto = {}
        for acceso in self.get_queryset().filter(activo=True):
            alertas = alertas_de_acceso(acceso, hoy)
            if not alertas:
                continue
            for alerta in alertas:
                por_alerta[alerta] = por_alerta.get(alerta, 0) + 1
            producto = acceso.instalacion.producto
            fila = por_producto.setdefault(
                producto.id,
                {
                    "id": str(producto.id),
                    "codigo": producto.codigo,
                    "nombre": producto.nombre,
                    "accesos": 0,
                },
            )
            fila["accesos"] += 1
        return Response(
            {
                "total": sum(f["accesos"] for f in por_producto.values()),
                "por_alerta": por_alerta,
                "productos": sorted(por_producto.values(), key=lambda f: f["codigo"]),
            }
        )
