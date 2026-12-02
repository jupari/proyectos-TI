from django.db import transaction
from django.db.models import F
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.core.choices import EstadoAprobacion
from apps.core.exceptions import ErrorConflicto
from apps.core.mixins import MixinAlcancePorRol
from apps.core.permissions import EsLiderDelProyectoOLectura
from apps.core.roles import codigos_roles_de
from apps.core.views import ViewSetBase
from apps.tablero.services import resumen_ejecucion as calcular_resumen_ejecucion

from .filters import FiltroProyecto
from .models import EntregableHito, FaseProyecto, Hito, Proyecto, RubroPresupuesto
from .serializers import (
    EntregableHitoSerializer,
    FaseProyectoSerializer,
    HitoSerializer,
    ProyectoDetalleSerializer,
    ProyectoEscrituraSerializer,
    ProyectoListaSerializer,
    RubroPresupuestoSerializer,
)
from .services import cambiar_estado, validar_pesos_fases


class PermisoProyecto(EsLiderDelProyectoOLectura):
    """Crear exige ADMIN o PMO; borrar exige ADMIN; editar exige ser
    gerente/líder técnico del proyecto (o ADMIN/PMO); leer no se restringe
    a nivel de objeto (el alcance de listado ya lo acota `MixinAlcancePorRol`)."""

    def has_permission(self, request, view):
        codigos = codigos_roles_de(request.user)
        if view.action == "create":
            return bool(codigos & {"ADMIN", "PMO"})
        if view.action == "destroy":
            return "ADMIN" in codigos
        return bool(request.user and request.user.is_authenticated)


class ProyectoViewSet(MixinAlcancePorRol, ViewSetBase):
    serializer_lectura_class = ProyectoListaSerializer
    serializer_escritura_class = ProyectoEscrituraSerializer
    permission_classes = [PermisoProyecto]
    filterset_class = FiltroProyecto
    search_fields = ["codigo", "nombre"]
    ordering_fields = [
        "codigo",
        "nombre",
        "estado",
        "prioridad",
        "fecha_inicio_plan",
        "fecha_fin_plan",
    ]

    def get_queryset(self):
        queryset = Proyecto.objects.select_related(
            "area_solicitante", "portafolio", "gerente", "lider_tecnico", "producto"
        )
        if self.request.query_params.get("activo") != "false":
            queryset = queryset.filter(activo=True)
        if self.action == "retrieve":
            queryset = queryset.prefetch_related("fases", "hitos__entregables", "rubros")
        return self.filtrar_por_rol(queryset)

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ProyectoDetalleSerializer
        return super().get_serializer_class()

    def perform_destroy(self, instance):
        tiene_ejecucion_aprobada = instance.registros_ejecucion.filter(
            activo=True, estado_aprobacion=EstadoAprobacion.APROBADO
        ).exists()
        if tiene_ejecucion_aprobada:
            raise ErrorConflicto("No se puede eliminar un proyecto con ejecución aprobada.")
        super().perform_destroy(instance)

    @extend_schema(
        summary="Cambia el estado del proyecto",
        description="Valida la transición contra el grafo de estados y sus precondiciones "
        "(docs/modelo-datos.md §3) y registra el cambio en la bitácora.",
        request={
            "application/json": {
                "type": "object",
                "properties": {
                    "estado": {"type": "string"},
                    "observacion": {"type": "string"},
                    "justificacion_hoja_de_vida": {"type": "string"},
                },
                "required": ["estado", "observacion"],
            }
        },
        responses=ProyectoDetalleSerializer,
    )
    @action(detail=True, methods=["post"], url_path="cambiar-estado")
    def cambiar_estado_action(self, request, pk=None):
        proyecto = self.get_object()
        faltantes = [campo for campo in ("estado", "observacion") if not request.data.get(campo)]
        if faltantes:
            raise ValidationError({campo: ["Este campo es obligatorio."] for campo in faltantes})

        cambiar_estado(
            proyecto,
            request.data["estado"],
            request.data["observacion"],
            request.user,
            justificacion_hoja_de_vida=request.data.get("justificacion_hoja_de_vida", ""),
        )
        pendientes = getattr(proyecto, "hoja_de_vida_pendiente", [])
        proyecto.refresh_from_db()
        serializer = ProyectoDetalleSerializer(proyecto, context=self.get_serializer_context())
        # Con el bloqueo apagado, cerrar sin la hoja de vida solo avisa: aquí van los avisos.
        return Response({**serializer.data, "hoja_de_vida_pendiente": pendientes})

    @extend_schema(
        summary="Lo que le falta a la hoja de vida para cambiar de estado",
        description="Para `CERRADO` y `PRODUCCION_SOPORTE`: los pendientes de la hoja de vida del "
        "producto, si el cambio quedaría bloqueado y si quien consulta puede justificarlo.",
        parameters=[OpenApiParameter("estado_nuevo", str, required=True)],
        responses={200: {"type": "object"}},
    )
    @action(detail=True, methods=["get"], url_path="hoja-de-vida-cierre")
    def hoja_de_vida_cierre(self, request, pk=None):
        from django.conf import settings

        from apps.productos.services import hoja_de_vida_pendiente

        from .services import ESTADOS_CON_HOJA_DE_VIDA

        proyecto = self.get_object()
        estado = request.query_params.get("estado_nuevo", "")
        pendientes = (
            hoja_de_vida_pendiente(proyecto, estado) if estado in ESTADOS_CON_HOJA_DE_VIDA else []
        )
        return Response(
            {
                "estado": estado,
                "pendientes": pendientes,
                "bloquea": bool(pendientes) and settings.HOJA_DE_VIDA_BLOQUEA_CIERRE,
                "puede_justificar": bool(codigos_roles_de(request.user) & {"ADMIN", "PMO"}),
            }
        )

    @extend_schema(
        summary="Crea el producto que deja el proyecto y lo asocia",
        request=None,
        responses={201: {"type": "object"}},
    )
    @action(detail=True, methods=["post"], url_path="crear-producto")
    def crear_producto_action(self, request, pk=None):
        from apps.productos.serializers import ProductoSerializer
        from apps.productos.services import crear_producto_desde_proyecto

        proyecto = self.get_object()
        if not (codigos_roles_de(request.user) & {"ADMIN", "PMO"}):
            raise PermissionDenied("Solo ADMIN y PMO crean productos.")
        producto = crear_producto_desde_proyecto(proyecto)
        return Response(ProductoSerializer(producto).data, status=201)

    @extend_schema(
        summary="KPIs del proyecto",
        description="Bloque `resumen_ejecucion` completo (docs/api-contrato.md §7).",
        responses={200: {"type": "object"}},
    )
    @action(detail=True, methods=["get"])
    def resumen(self, request, pk=None):
        proyecto = self.get_object()
        resumen = calcular_resumen_ejecucion(proyecto)
        resumen["fecha_corte"] = resumen["fecha_corte"].isoformat()
        return Response(resumen)

    @extend_schema(summary="Fases del proyecto", responses=FaseProyectoSerializer(many=True))
    @action(detail=True, methods=["get"])
    def fases(self, request, pk=None):
        proyecto = self.get_object()
        serializer = FaseProyectoSerializer(proyecto.fases.filter(activo=True), many=True)
        return Response(serializer.data)

    @extend_schema(
        summary="Guarda todas las fases del proyecto en una sola transacción",
        description="docs/plan/fase-05-proyectos-presupuesto.md (adenda): reemplaza la lista "
        "completa de fases activas — crea las que no traen `id`, actualiza las que sí, y da "
        "de baja (lógica) las que ya no vienen en la lista — y valida que la suma de `peso` "
        "sea 100 una sola vez al final, en vez de en cada fila como exige "
        "`POST /fases-proyecto/`: redistribuir pesos entre fases existentes es imposible "
        "guardándolas una por una. Lista vacía = borra todas las fases, sin exigir 100.",
        request={
            "application/json": {
                "type": "object",
                "properties": {"fases": {"type": "array", "items": {"type": "object"}}},
                "required": ["fases"],
            }
        },
        responses=FaseProyectoSerializer(many=True),
    )
    @action(detail=True, methods=["post"], url_path="fases/guardar-lote")
    def guardar_fases_lote(self, request, pk=None):
        proyecto = self.get_object()
        datos = request.data.get("fases")
        if not isinstance(datos, list):
            raise ValidationError({"fases": ["Debe ser una lista de fases."]})

        with transaction.atomic():
            # Despeja los `orden` actuales antes de reasignarlos: si dos fases
            # intercambian su orden, actualizarlas una por una chocaría contra
            # `faseproyecto_orden_unico` (una todavía tendría el valor que la
            # otra está por tomar).
            proyecto.fases.filter(activo=True).update(orden=F("orden") + 100000)

            fases_guardadas = []
            ids_enviados = set()
            for item in datos:
                fase_id = item.get("id")
                instancia = proyecto.fases.filter(id=fase_id).first() if fase_id else None
                serializer = FaseProyectoSerializer(
                    instancia, data={**item, "proyecto": str(proyecto.id)}
                )
                serializer.is_valid(raise_exception=True)
                fase = serializer.save()
                ids_enviados.add(fase.id)
                fases_guardadas.append(fase)

            for fase in proyecto.fases.filter(activo=True).exclude(id__in=ids_enviados):
                fase.eliminar_logico(
                    usuario=request.user if request.user.is_authenticated else None
                )

            if datos:
                validar_pesos_fases(proyecto)

        fases_guardadas.sort(key=lambda f: f.orden)
        return Response(FaseProyectoSerializer(fases_guardadas, many=True).data)

    @extend_schema(summary="Hitos del proyecto", responses=HitoSerializer(many=True))
    @action(detail=True, methods=["get"])
    def hitos(self, request, pk=None):
        proyecto = self.get_object()
        serializer = HitoSerializer(
            proyecto.hitos.filter(activo=True).prefetch_related("entregables"), many=True
        )
        return Response(serializer.data)

    @extend_schema(
        summary="Rubros de presupuesto del proyecto",
        responses=RubroPresupuestoSerializer(many=True),
    )
    @action(detail=True, methods=["get"])
    def rubros(self, request, pk=None):
        proyecto = self.get_object()
        serializer = RubroPresupuestoSerializer(proyecto.rubros.filter(activo=True), many=True)
        return Response(serializer.data)

    @extend_schema(
        summary="Recursos planeados del proyecto",
        description="Asignaciones activas del proyecto: horas, costo, periodo y fase por "
        "recurso (docs/plan/fase-06-recursos-asignacion.md §6.2).",
        responses={200: {"type": "array", "items": {"type": "object"}}},
    )
    @action(detail=True, methods=["get"], url_path="recursos-planeados")
    def recursos_planeados(self, request, pk=None):
        from apps.recursos.serializers import AsignacionRecursoSerializer

        proyecto = self.get_object()
        serializer = AsignacionRecursoSerializer(
            proyecto.asignaciones.filter(activo=True).select_related("recurso", "fase"),
            many=True,
        )
        return Response(serializer.data)

    @extend_schema(
        summary="Cronograma del proyecto",
        description="Filas listas para el diagrama de Gantt de solo lectura del frontend: "
        "una por tarea, ordenadas por fase y fecha de inicio plan, con sus dependencias "
        "entrantes (docs/plan/fase-07-tareas-programacion.md §7.2.6). Dos consultas en total, "
        "sin N+1 por tarea.",
        responses={200: {"type": "array", "items": {"type": "object"}}},
    )
    @action(detail=True, methods=["get"])
    def cronograma(self, request, pk=None):
        from apps.tareas.models import DependenciaTarea, Tarea

        proyecto = self.get_object()
        tareas = list(
            Tarea.objects.filter(proyecto=proyecto, activo=True).select_related(
                "fase", "responsable"
            )
        )

        dependencias_por_tarea: dict = {}
        ids_tareas = [tarea.id for tarea in tareas]
        dependencias = DependenciaTarea.objects.filter(
            activo=True, tarea_destino_id__in=ids_tareas
        ).values("tarea_destino_id", "tarea_origen_id", "tipo", "dias_desfase")
        for dependencia in dependencias:
            dependencias_por_tarea.setdefault(dependencia["tarea_destino_id"], []).append(
                {
                    "tarea_id": str(dependencia["tarea_origen_id"]),
                    "tipo": dependencia["tipo"],
                    "dias_desfase": dependencia["dias_desfase"],
                }
            )

        mapa_tareas = {tarea.id: tarea for tarea in tareas}
        niveles: dict = {}

        def nivel_de(tarea):
            if tarea.id in niveles:
                return niveles[tarea.id]
            if tarea.tarea_padre_id is None or tarea.tarea_padre_id not in mapa_tareas:
                niveles[tarea.id] = 1
            else:
                niveles[tarea.id] = 1 + nivel_de(mapa_tareas[tarea.tarea_padre_id])
            return niveles[tarea.id]

        filas_ordenadas = sorted(
            tareas, key=lambda t: (t.fase.orden if t.fase_id else 10_000, t.fecha_inicio_plan)
        )

        return Response(
            [
                {
                    "tarea_id": str(tarea.id),
                    "codigo": tarea.codigo,
                    "nombre": tarea.nombre,
                    "nivel": nivel_de(tarea),
                    "fase": tarea.fase.nombre if tarea.fase_id else None,
                    "inicio_plan": tarea.fecha_inicio_plan.isoformat(),
                    "fin_plan": tarea.fecha_fin_plan.isoformat(),
                    "inicio_real": (
                        tarea.fecha_inicio_real.isoformat() if tarea.fecha_inicio_real else None
                    ),
                    "fin_real": tarea.fecha_fin_real.isoformat() if tarea.fecha_fin_real else None,
                    "avance": str(tarea.avance),
                    "estado": tarea.estado,
                    "responsable": tarea.responsable.nombre if tarea.responsable_id else None,
                    "dependencias": dependencias_por_tarea.get(tarea.id, []),
                }
                for tarea in filas_ordenadas
            ]
        )

    @extend_schema(
        summary="Plan vs. ejecutado por recurso y por mes",
        description="docs/plan/fase-08-ejecucion-ingesta.md §8.2.4.",
        responses={200: {"type": "object"}},
    )
    @action(detail=True, methods=["get"])
    def ejecucion(self, request, pk=None):
        from apps.ejecucion.services import comparativo_por_mes, comparativo_por_recurso

        proyecto = self.get_object()
        return Response(
            {
                "por_recurso": comparativo_por_recurso(proyecto),
                "por_mes": comparativo_por_mes(proyecto),
            }
        )

    @extend_schema(
        summary="Expediente digital del proyecto",
        description="docs/plan/fase-09-seguimiento-expediente.md §9.2.4.",
        parameters=[
            OpenApiParameter("pagina", int, required=False),
            OpenApiParameter("tamano", int, required=False),
        ],
        responses={200: {"type": "object"}},
    )
    @action(detail=True, methods=["get"])
    def expediente(self, request, pk=None):
        from apps.expediente.serializers import (
            DocumentoExpedienteSerializer,
            EntradaBitacoraSerializer,
        )
        from apps.expediente.services import armar_expediente

        proyecto = self.get_object()
        try:
            pagina = max(1, int(request.query_params.get("pagina", 1)))
            tamano = max(1, min(200, int(request.query_params.get("tamano", 50))))
        except ValueError as exc:
            raise ValidationError({"pagina": ["Debe ser un entero."]}) from exc

        datos = armar_expediente(proyecto, pagina=pagina, tamano_pagina=tamano)
        contexto = self.get_serializer_context()
        return Response(
            {
                "documentos_por_categoria": {
                    categoria: DocumentoExpedienteSerializer(
                        documentos, many=True, context=contexto
                    ).data
                    for categoria, documentos in datos["documentos_por_categoria"].items()
                },
                "linea_tiempo": EntradaBitacoraSerializer(datos["linea_tiempo"], many=True).data,
                "total_eventos_linea_tiempo": datos["total_eventos_linea_tiempo"],
                "totales": datos["totales"],
            }
        )

    @extend_schema(
        summary="Exporta el expediente a PDF",
        responses={200: {"type": "string", "format": "binary"}},
    )
    @action(detail=True, methods=["get"], url_path="expediente/exportar")
    def exportar_expediente(self, request, pk=None):
        from django.http import HttpResponse

        from apps.expediente.pdf import generar_pdf_expediente
        from apps.expediente.services import armar_expediente

        proyecto = self.get_object()
        datos = armar_expediente(proyecto, pagina=1, tamano_pagina=10_000)
        contenido_pdf = generar_pdf_expediente(proyecto, datos)
        respuesta = HttpResponse(contenido_pdf, content_type="application/pdf")
        nombre_archivo = f"expediente-{proyecto.codigo}.pdf"
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre_archivo}"'
        return respuesta


class FaseProyectoViewSet(ViewSetBase):
    """Crear/editar una fase a la vez. Para repartir el peso entre varias
    fases en un solo guardado (lo único que de verdad hace falta en la
    pantalla de edición), usar `POST /proyectos/{id}/fases/guardar-lote/`
    en su lugar."""

    queryset = FaseProyecto.objects.select_related("proyecto")
    serializer_lectura_class = FaseProyectoSerializer
    serializer_escritura_class = FaseProyectoSerializer
    permission_classes = [EsLiderDelProyectoOLectura]
    filterset_fields = ["proyecto", "estado"]
    ordering_fields = ["orden", "fecha_inicio_plan"]

    @transaction.atomic
    def perform_create(self, serializer):
        super().perform_create(serializer)
        validar_pesos_fases(serializer.instance.proyecto)

    @transaction.atomic
    def perform_update(self, serializer):
        super().perform_update(serializer)
        validar_pesos_fases(serializer.instance.proyecto)


class HitoViewSet(ViewSetBase):
    queryset = Hito.objects.select_related("proyecto")
    serializer_lectura_class = HitoSerializer
    serializer_escritura_class = HitoSerializer
    permission_classes = [EsLiderDelProyectoOLectura]
    filterset_fields = ["proyecto", "estado", "es_entregable"]
    ordering_fields = ["fecha_plan"]


class EntregableHitoViewSet(ViewSetBase):
    queryset = EntregableHito.objects.select_related("proyecto", "hito")
    serializer_lectura_class = EntregableHitoSerializer
    serializer_escritura_class = EntregableHitoSerializer
    permission_classes = [EsLiderDelProyectoOLectura]
    filterset_fields = ["proyecto", "hito", "estado"]
    ordering_fields = ["creado_en"]


class RubroPresupuestoViewSet(ViewSetBase):
    queryset = RubroPresupuesto.objects.select_related("proyecto")
    serializer_lectura_class = RubroPresupuestoSerializer
    serializer_escritura_class = RubroPresupuestoSerializer
    permission_classes = [EsLiderDelProyectoOLectura]
    filterset_fields = ["proyecto", "categoria"]
    ordering_fields = ["categoria"]
