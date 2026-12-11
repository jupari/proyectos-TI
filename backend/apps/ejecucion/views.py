import datetime

from django.conf import settings
from django.db.models import BooleanField, Case, Exists, OuterRef, Prefetch, Q, Sum, Value, When
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.choices import EstadoAprobacion, OrigenRegistro
from apps.core.exceptions import ErrorConflicto
from apps.core.mixins import MixinAlcancePorRol
from apps.core.roles import ROLES_ALCANCE_TOTAL, codigos_roles_de, resolver_proyecto_de_instancia
from apps.core.views import ViewSetBase
from apps.recursos.models import Recurso
from apps.tareas.importacion_jira import simular_importacion_tareas
from apps.tareas.importar_jira import importar_tareas_jira
from apps.tareas.models import Tarea

from . import cronometro as servicio_cronometro
from . import reporte_tiempo as servicio_reporte_tiempo
from .filters import FiltroGastoEjecutado, FiltroRegistroEjecucion, FiltroRegistroTrabajo
from .integraciones.jira_tempo import ClienteJiraTempo
from .models import (
    ConfiguracionImportacionJira,
    GastoEjecutado,
    RegistroEjecucion,
    RegistroTrabajo,
)
from .serializers import (
    EnviarTrabajosSerializer,
    GastoEjecutadoSerializer,
    RegistroEjecucionSerializer,
    RegistroTrabajoCambioSerializer,
    RegistroTrabajoEntradaSerializer,
    RegistroTrabajoSerializer,
)
from .services import aprobar as aprobar_registro
from .services import (
    aprobar_gasto,
    carga_lote,
    enviar_gasto,
    importar_horas_jira,
    personas_jira_sin_mapear,
    reabrir_gasto,
    rechazar_gasto,
)
from .services import enviar as enviar_registro
from .services import reabrir as reabrir_registro
from .services import rechazar as rechazar_registro
from .trabajo import (
    actualizar_trabajo,
    eliminar_trabajo,
    enviar_pendientes,
    registrar_trabajo,
)

VARIABLES_JIRA_REQUERIDAS = ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN", "TEMPO_API_TOKEN")

ESTADOS_EDITABLES = (EstadoAprobacion.BORRADOR, EstadoAprobacion.RECHAZADO)


class PermisoRegistroEjecucion(BasePermission):
    """ADMIN: todo. PMO: todo salvo borrar. LIDER: todo en sus proyectos
    salvo borrar y reabrir. RECURSO: solo sobre sus propios registros, sin
    aprobar/rechazar/reabrir ni borrar. `aprobar`/`rechazar` exigen además
    PMO o LIDER **del proyecto**; `reabrir` exige PMO (ADMIN ya cubierto
    arriba). "Nadie aprueba su propio registro" se valida en
    `apps.ejecucion.services` porque depende de `registrado_por`, un dato
    del objeto, no solo del rol."""

    def has_permission(self, request, view):
        codigos = codigos_roles_de(request.user)
        if "ADMIN" in codigos:
            return True
        if request.method == "DELETE":
            return False

        action_actual = getattr(view, "action", None)
        if action_actual == "reabrir":
            return "PMO" in codigos
        if action_actual in ("aprobar", "rechazar"):
            return bool(codigos & {"PMO", "LIDER"})
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)

        if action_actual == "create":
            if "PMO" in codigos:
                return True
            if "LIDER" in codigos:
                proyecto_id = request.data.get("proyecto")
                if not proyecto_id:
                    return True
                from apps.proyectos.models import Proyecto

                usuario = request.user
                return Proyecto.objects.filter(
                    Q(pk=proyecto_id) & (Q(gerente=usuario) | Q(lider_tecnico=usuario))
                ).exists()
            if "RECURSO" in codigos:
                recurso_id = request.data.get("recurso")
                recurso_propio = getattr(request.user, "recurso", None)
                if not recurso_id or recurso_propio is None:
                    return True  # datos incompletos: el serializer lo rechaza
                return str(recurso_propio.id) == str(recurso_id)
            return False

        # update / partial_update / enviar / lote
        return bool(codigos & {"PMO", "LIDER", "RECURSO"})

    def has_object_permission(self, request, view, obj):
        codigos = codigos_roles_de(request.user)
        if "ADMIN" in codigos:
            return True
        if request.method == "DELETE":
            return False

        action_actual = getattr(view, "action", None)
        usuario = request.user

        if action_actual in ("aprobar", "rechazar"):
            if "PMO" in codigos:
                return True
            if "LIDER" in codigos:
                proyecto = resolver_proyecto_de_instancia(obj)
                return proyecto is not None and (
                    proyecto.gerente_id == usuario.id or proyecto.lider_tecnico_id == usuario.id
                )
            return False
        if action_actual == "reabrir":
            return "PMO" in codigos
        if request.method in SAFE_METHODS:
            return True

        if "PMO" in codigos:
            return True
        if "LIDER" in codigos:
            proyecto = resolver_proyecto_de_instancia(obj)
            return proyecto is not None and (
                proyecto.gerente_id == usuario.id or proyecto.lider_tecnico_id == usuario.id
            )
        if "RECURSO" in codigos:
            recurso = getattr(usuario, "recurso", None)
            return recurso is not None and obj.recurso_id == recurso.id
        return False


class PermisoGastoEjecutado(BasePermission):
    """ADMIN: todo. PMO: todo salvo borrar. LIDER: solo listar y crear en
    sus proyectos (docs/api-contrato.md §8: "L C *propios*", sin editar ni
    aprobar). RECURSO y CONSULTA-sin-autenticar: sin acceso; CONSULTA solo
    lectura."""

    def has_permission(self, request, view):
        codigos = codigos_roles_de(request.user)
        if "ADMIN" in codigos:
            return True
        if request.method == "DELETE":
            return False

        action_actual = getattr(view, "action", None)
        if action_actual in ("reabrir", "aprobar", "rechazar"):
            return "PMO" in codigos
        if request.method in SAFE_METHODS:
            return bool(codigos & {"PMO", "LIDER", "CONSULTA"})

        if action_actual == "create":
            if "PMO" in codigos:
                return True
            if "LIDER" in codigos:
                proyecto_id = request.data.get("proyecto")
                if not proyecto_id:
                    return True
                from apps.proyectos.models import Proyecto

                usuario = request.user
                return Proyecto.objects.filter(
                    Q(pk=proyecto_id) & (Q(gerente=usuario) | Q(lider_tecnico=usuario))
                ).exists()
            return False

        # update / partial_update / enviar: solo PMO (y ADMIN, ya cubierto)
        return "PMO" in codigos

    def has_object_permission(self, request, view, obj):
        codigos = codigos_roles_de(request.user)
        if "ADMIN" in codigos:
            return True
        if request.method == "DELETE":
            return False
        if request.method in SAFE_METHODS:
            return bool(codigos & {"PMO", "LIDER", "CONSULTA"})
        return "PMO" in codigos


class RegistroEjecucionViewSet(MixinAlcancePorRol, ViewSetBase):
    serializer_lectura_class = RegistroEjecucionSerializer
    serializer_escritura_class = RegistroEjecucionSerializer
    permission_classes = [PermisoRegistroEjecucion]
    filterset_class = FiltroRegistroEjecucion
    ordering_fields = ["periodo_inicio", "horas", "estado_aprobacion"]

    def get_queryset(self):
        queryset = RegistroEjecucion.objects.select_related(
            "proyecto", "tarea", "recurso", "aprobado_por", "registrado_por"
        ).prefetch_related(
            Prefetch(
                "trabajos",
                queryset=RegistroTrabajo.objects.filter(activo=True).order_by("fecha", "creado_en"),
                to_attr="trabajos_activos",
            )
        )
        # Posible duplicado: el mismo recurso y tarea con horas del tablero y de Jira/Tempo en
        # fechas que se cruzan. Solo se marca; el aprobador decide.
        otro = RegistroEjecucion.objects.filter(
            activo=True,
            recurso=OuterRef("recurso"),
            tarea=OuterRef("tarea"),
            periodo_inicio__lte=OuterRef("periodo_fin"),
            periodo_fin__gte=OuterRef("periodo_inicio"),
            origen__in=[OrigenRegistro.TABLERO, OrigenRegistro.JIRA],
        ).exclude(
            Q(pk=OuterRef("pk"))
            | Q(origen=OuterRef("origen"))
            | Q(estado_aprobacion=EstadoAprobacion.RECHAZADO)
        )
        queryset = queryset.annotate(
            posible_duplicado=Case(
                When(
                    Q(tarea__isnull=False)
                    & Q(origen__in=[OrigenRegistro.TABLERO, OrigenRegistro.JIRA])
                    & ~Q(estado_aprobacion=EstadoAprobacion.RECHAZADO),
                    then=Exists(otro),
                ),
                default=Value(False),
                output_field=BooleanField(),
            )
        )
        if self.request.query_params.get("activo") != "false":
            queryset = queryset.filter(activo=True)
        return self.filtrar_por_rol(queryset)

    def _responder_con_advertencias(self, serializer, status_code):
        datos = dict(serializer.data)
        datos["advertencias"] = getattr(serializer, "advertencias", [])
        return Response(datos, status=status_code)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        respuesta = self._responder_con_advertencias(serializer, status.HTTP_201_CREATED)
        respuesta["Location"] = headers.get("Location")
        return respuesta

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        if instance.origen == OrigenRegistro.TABLERO:
            raise ErrorConflicto(
                "Este registro se arma con el tiempo registrado en las tareas: corríjalo "
                "desde los registros de trabajo, no aquí."
            )
        if instance.estado_aprobacion not in ESTADOS_EDITABLES:
            raise ErrorConflicto(
                "El registro no está en borrador ni rechazado. Reabra el registro para "
                "modificarlo."
            )
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return self._responder_con_advertencias(serializer, status.HTTP_200_OK)

    @extend_schema(summary="Envía el registro a aprobación (BORRADOR/RECHAZADO → ENVIADO)")
    @action(detail=True, methods=["post"])
    def enviar(self, request, pk=None):
        registro = self.get_object()
        enviar_registro(registro, request.user)
        return Response(self.get_serializer(registro).data)

    @extend_schema(summary="Aprueba el registro (ENVIADO → APROBADO)")
    @action(detail=True, methods=["post"])
    def aprobar(self, request, pk=None):
        registro = self.get_object()
        aprobar_registro(registro, request.user)
        return Response(self.get_serializer(registro).data)

    @extend_schema(
        summary="Rechaza el registro (ENVIADO → RECHAZADO)",
        request={
            "application/json": {
                "type": "object",
                "properties": {"motivo_rechazo": {"type": "string"}},
                "required": ["motivo_rechazo"],
            }
        },
    )
    @action(detail=True, methods=["post"])
    def rechazar(self, request, pk=None):
        registro = self.get_object()
        rechazar_registro(registro, request.data.get("motivo_rechazo", ""), request.user)
        return Response(self.get_serializer(registro).data)

    @extend_schema(summary="Reabre el registro para corrección (APROBADO → ENVIADO)")
    @action(detail=True, methods=["post"])
    def reabrir(self, request, pk=None):
        registro = self.get_object()
        reabrir_registro(registro, request.user)
        return Response(self.get_serializer(registro).data)

    @extend_schema(
        summary="Carga varios registros de una vez",
        description="No es atómico por registro: los válidos se guardan aunque otros fallen "
        "(docs/api-contrato.md §6).",
        request={
            "application/json": {
                "type": "object",
                "properties": {"registros": {"type": "array", "items": {"type": "object"}}},
            }
        },
        responses={200: {"type": "object"}},
    )
    @action(detail=False, methods=["post"])
    def lote(self, request):
        lista_datos = request.data.get("registros")
        if not isinstance(lista_datos, list):
            raise ValidationError({"registros": ["Debe ser una lista de registros."]})
        creados, errores = carga_lote(lista_datos, self.get_serializer_context())
        return Response({"creados": len(creados), "errores": errores})

    @extend_schema(
        summary="Resumen agregado de registros aprobados",
        parameters=[
            OpenApiParameter("proyecto", str, required=True),
            OpenApiParameter(
                "agrupar_por", str, required=False, description="recurso | tarea | mes"
            ),
        ],
        responses={200: {"type": "array", "items": {"type": "object"}}},
    )
    @action(detail=False, methods=["get"])
    def resumen(self, request):
        proyecto_id = request.query_params.get("proyecto")
        agrupar_por = request.query_params.get("agrupar_por", "recurso")
        if not proyecto_id:
            raise ValidationError({"proyecto": ["Debe indicar ?proyecto=."]})
        if agrupar_por not in ("recurso", "tarea", "mes"):
            raise ValidationError({"agrupar_por": ["Debe ser recurso, tarea o mes."]})

        base = self.filtrar_por_rol(
            RegistroEjecucion.objects.filter(
                activo=True, proyecto_id=proyecto_id, estado_aprobacion=EstadoAprobacion.APROBADO
            )
        )

        if agrupar_por == "recurso":
            filas = base.values("recurso", "recurso__nombre").annotate(
                horas=Sum("horas"), costo=Sum("costo")
            ).order_by("recurso__nombre")
            resultado = [
                {
                    "recurso": str(f["recurso"]),
                    "recurso_nombre": f["recurso__nombre"],
                    "horas": f["horas"],
                    "costo": f["costo"],
                }
                for f in filas
            ]
        elif agrupar_por == "tarea":
            filas = base.values("tarea", "tarea__codigo").annotate(
                horas=Sum("horas"), costo=Sum("costo")
            ).order_by("tarea__codigo")
            resultado = [
                {
                    "tarea": str(f["tarea"]) if f["tarea"] else None,
                    "tarea_codigo": f["tarea__codigo"],
                    "horas": f["horas"],
                    "costo": f["costo"],
                }
                for f in filas
            ]
        else:
            filas = (
                base.values("periodo_inicio__year", "periodo_inicio__month")
                .annotate(horas=Sum("horas"), costo=Sum("costo"))
                .order_by("periodo_inicio__year", "periodo_inicio__month")
            )
            resultado = [
                {
                    "anio": f["periodo_inicio__year"],
                    "mes": f["periodo_inicio__month"],
                    "horas": f["horas"],
                    "costo": f["costo"],
                }
                for f in filas
            ]
        return Response(resultado)


class GastoEjecutadoViewSet(MixinAlcancePorRol, ViewSetBase):
    serializer_lectura_class = GastoEjecutadoSerializer
    serializer_escritura_class = GastoEjecutadoSerializer
    permission_classes = [PermisoGastoEjecutado]
    filterset_class = FiltroGastoEjecutado
    ordering_fields = ["fecha", "monto"]

    def get_queryset(self):
        queryset = GastoEjecutado.objects.select_related("proyecto", "rubro", "aprobado_por")
        if self.request.query_params.get("activo") != "false":
            queryset = queryset.filter(activo=True)
        return self.filtrar_por_rol(queryset)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        if instance.estado_aprobacion not in ESTADOS_EDITABLES:
            raise ErrorConflicto(
                "El gasto no está en borrador ni rechazado. Reabra el gasto para modificarlo."
            )
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(serializer.data)

    @extend_schema(summary="Envía el gasto a aprobación (BORRADOR/RECHAZADO → ENVIADO)")
    @action(detail=True, methods=["post"])
    def enviar(self, request, pk=None):
        gasto = self.get_object()
        enviar_gasto(gasto, request.user)
        return Response(self.get_serializer(gasto).data)

    @extend_schema(summary="Aprueba el gasto (ENVIADO → APROBADO)")
    @action(detail=True, methods=["post"])
    def aprobar(self, request, pk=None):
        gasto = self.get_object()
        aprobar_gasto(gasto, request.user)
        return Response(self.get_serializer(gasto).data)

    @extend_schema(
        summary="Rechaza el gasto (ENVIADO → RECHAZADO)",
        request={
            "application/json": {
                "type": "object",
                "properties": {"motivo_rechazo": {"type": "string"}},
                "required": ["motivo_rechazo"],
            }
        },
    )
    @action(detail=True, methods=["post"])
    def rechazar(self, request, pk=None):
        gasto = self.get_object()
        rechazar_gasto(gasto, request.data.get("motivo_rechazo", ""), request.user)
        return Response(self.get_serializer(gasto).data)

    @extend_schema(summary="Reabre el gasto para corrección (APROBADO → ENVIADO)")
    @action(detail=True, methods=["post"])
    def reabrir(self, request, pk=None):
        gasto = self.get_object()
        reabrir_gasto(gasto, request.user)
        return Response(self.get_serializer(gasto).data)


class PermisoSoloAdminPmoLectura(BasePermission):
    """`ADMIN` y `PMO` pueden usarlo; el resto, no (fase 12: ni siquiera
    lectura, porque expone datos crudos de un sistema externo)."""

    def has_permission(self, request, view):
        return bool(codigos_roles_de(request.user) & {"ADMIN", "PMO"})


class PermisoSoloAdmin(BasePermission):
    def has_permission(self, request, view):
        return "ADMIN" in codigos_roles_de(request.user)


class IntegracionJiraProyectosView(APIView):
    """`GET /integraciones/jira/proyectos/`: lista en vivo de los proyectos
    de Jira visibles para el token configurado, para elegir a mano cuál
    corresponde a `Proyecto.clave_jira` (fase 12; nunca se escribe a mano)."""

    permission_classes = [PermisoSoloAdminPmoLectura]

    @extend_schema(
        summary="Lista en vivo los proyectos de Jira (fase 12)",
        responses={200: {"type": "array", "items": {"type": "object"}}},
    )
    def get(self, request):
        proyectos = ClienteJiraTempo().listar_proyectos()
        return Response(proyectos)


class PersonasJiraSinMapearView(APIView):
    """`GET /integraciones/jira/personas-sin-mapear/?desde=&hasta=`: cuentas
    de Jira con worklogs en el rango que no resuelven a ningún `Recurso`
    (fase 12, adenda), para que el admin las asocie a mano desde
    `/admin/integraciones` cuando el correo no está disponible por la API."""

    permission_classes = [PermisoSoloAdminPmoLectura]

    @extend_schema(
        summary="Lista las personas de Jira sin Recurso asociado (fase 12)",
        parameters=[
            OpenApiParameter("desde", str, description="YYYY-MM-DD", required=True),
            OpenApiParameter("hasta", str, description="YYYY-MM-DD", required=True),
        ],
        responses={200: {"type": "array", "items": {"type": "object"}}},
    )
    def get(self, request):
        faltantes = [
            nombre for nombre in VARIABLES_JIRA_REQUERIDAS if not getattr(settings, nombre)
        ]
        if faltantes:
            raise ValidationError(
                {"__all__": [f"Faltan las variables de entorno: {', '.join(faltantes)}."]}
            )

        desde_raw = request.query_params.get("desde")
        hasta_raw = request.query_params.get("hasta")
        if not desde_raw or not hasta_raw:
            raise ValidationError({"desde": ["Debe indicar ?desde= y ?hasta=."]})
        try:
            desde = datetime.date.fromisoformat(desde_raw)
            hasta = datetime.date.fromisoformat(hasta_raw)
        except ValueError as exc:
            raise ValidationError({"desde": ["Fecha inválida, use YYYY-MM-DD."]}) from exc
        if hasta < desde:
            raise ValidationError({"hasta": ["Debe ser igual o posterior a desde."]})

        return Response(personas_jira_sin_mapear(desde, hasta))


class SimularImportacionTareasJiraView(APIView):
    """`POST /integraciones/jira/tareas/simular/` (`ADMIN` y `PMO`): lee las
    incidencias de un proyecto de Jira y devuelve qué traería la importación de
    tareas, historias y sprints (fase 14). Solo lectura: no escribe nada."""

    permission_classes = [PermisoSoloAdminPmoLectura]

    @extend_schema(
        summary="Simula la importación de tareas, historias y sprints de Jira (fase 14)",
        request={
            "application/json": {
                "type": "object",
                "properties": {
                    "clave_proyecto": {"type": "string"},
                    "desde": {"type": "string", "format": "date"},
                },
                "required": ["clave_proyecto"],
            }
        },
        responses={200: {"type": "object"}},
    )
    def post(self, request):
        faltantes = [
            nombre for nombre in VARIABLES_JIRA_REQUERIDAS if not getattr(settings, nombre)
        ]
        if faltantes:
            raise ValidationError(
                {"__all__": [f"Faltan las variables de entorno: {', '.join(faltantes)}."]}
            )

        clave = (request.data.get("clave_proyecto") or "").strip()
        if not clave:
            raise ValidationError({"clave_proyecto": ["Debe indicar el proyecto de Jira."]})
        desde = None
        if request.data.get("desde"):
            try:
                desde = datetime.date.fromisoformat(request.data["desde"])
            except ValueError as exc:
                raise ValidationError({"desde": ["Fecha inválida, use YYYY-MM-DD."]}) from exc

        return Response(simular_importacion_tareas(clave, desde))


class ImportarTareasJiraView(APIView):
    """`POST /integraciones/jira/tareas/importar/` (solo `ADMIN`): importa las
    historias, tareas y sprints de un proyecto de Jira ya asociado a un
    proyecto de la aplicación (fase 14). Con `dry_run` lo prueba y deshace."""

    permission_classes = [PermisoSoloAdmin]

    @extend_schema(
        summary="Importa tareas, historias y sprints desde Jira (fase 14)",
        request={
            "application/json": {
                "type": "object",
                "properties": {
                    "clave_proyecto": {"type": "string"},
                    "desde": {"type": "string", "format": "date"},
                    "dry_run": {"type": "boolean"},
                },
                "required": ["clave_proyecto"],
            }
        },
        responses={200: {"type": "object"}},
    )
    def post(self, request):
        faltantes = [
            nombre for nombre in VARIABLES_JIRA_REQUERIDAS if not getattr(settings, nombre)
        ]
        if faltantes:
            raise ValidationError(
                {"__all__": [f"Faltan las variables de entorno: {', '.join(faltantes)}."]}
            )

        clave = (request.data.get("clave_proyecto") or "").strip()
        if not clave:
            raise ValidationError({"clave_proyecto": ["Debe indicar el proyecto de Jira."]})
        desde = None
        if request.data.get("desde"):
            try:
                desde = datetime.date.fromisoformat(request.data["desde"])
            except ValueError as exc:
                raise ValidationError({"desde": ["Fecha inválida, use YYYY-MM-DD."]}) from exc

        resumen = importar_tareas_jira(
            clave, desde, dry_run=bool(request.data.get("dry_run")), usuario=request.user
        )
        return Response(resumen)


class ConfiguracionImportacionJiraSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfiguracionImportacionJira
        fields = ["auto_aprobar_importados"]


class ConfiguracionImportacionJiraView(RetrieveUpdateAPIView):
    """`GET`/`PATCH /configuracion-importacion-jira/`: la única fila de
    `ConfiguracionImportacionJira`, sin `{id}` en la ruta (fase 12)."""

    serializer_class = ConfiguracionImportacionJiraSerializer
    permission_classes = [PermisoSoloAdmin]
    http_method_names = ["get", "patch", "options"]

    def get_object(self):
        return ConfiguracionImportacionJira.obtener()


class ImportarHorasJiraView(APIView):
    """`POST /integraciones/jira/importar/` (solo `ADMIN`): dispara
    `importar_horas_jira` con las fechas y el modo de aprobación que elige
    quien lo llama, sin pasar por la terminal (fase 12, adenda: antes el
    único disparo era el comando de gestión)."""

    permission_classes = [PermisoSoloAdmin]

    @extend_schema(
        summary="Dispara la importación de horas desde Jira/Tempo (fase 12)",
        request={
            "application/json": {
                "type": "object",
                "properties": {
                    "desde": {"type": "string", "format": "date"},
                    "hasta": {"type": "string", "format": "date"},
                    "dry_run": {"type": "boolean"},
                    "auto_aprobar": {"type": "boolean"},
                },
                "required": ["desde", "hasta"],
            }
        },
        responses={200: {"type": "object"}},
    )
    def post(self, request):
        faltantes = [
            nombre for nombre in VARIABLES_JIRA_REQUERIDAS if not getattr(settings, nombre)
        ]
        if faltantes:
            raise ValidationError(
                {"__all__": [f"Faltan las variables de entorno: {', '.join(faltantes)}."]}
            )

        desde_raw = request.data.get("desde")
        hasta_raw = request.data.get("hasta")
        if not desde_raw or not hasta_raw:
            raise ValidationError({"desde": ["Debe indicar desde y hasta."]})
        try:
            desde = datetime.date.fromisoformat(desde_raw)
            hasta = datetime.date.fromisoformat(hasta_raw)
        except ValueError as exc:
            raise ValidationError({"desde": ["Fecha inválida, use YYYY-MM-DD."]}) from exc
        if hasta < desde:
            raise ValidationError({"hasta": ["Debe ser igual o posterior a desde."]})

        auto_aprobar = request.data.get("auto_aprobar")
        resumen = importar_horas_jira(
            desde,
            hasta,
            dry_run=bool(request.data.get("dry_run")),
            auto_aprobar=auto_aprobar if auto_aprobar is not None else None,
        )
        return Response(resumen)


def _es_gestor_del_proyecto(usuario, proyecto):
    return proyecto.gerente_id == usuario.id or proyecto.lider_tecnico_id == usuario.id


class PermisoRegistroTrabajo(BasePermission):
    """Lectura: cualquier usuario autenticado (el queryset ya acota el alcance). Escritura:
    ADMIN y PMO sobre todo; LIDER sobre sus proyectos; RECURSO sobre su propio tiempo. Quien
    puede registrar a nombre de quién se resuelve en `RegistroTrabajoViewSet.create`, porque
    depende de la tarea enviada."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return bool(codigos_roles_de(request.user) & {"ADMIN", "PMO", "LIDER", "RECURSO"})

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        usuario = request.user
        codigos = codigos_roles_de(usuario)
        if codigos & {"ADMIN", "PMO"}:
            return True
        if "LIDER" in codigos and _es_gestor_del_proyecto(usuario, obj.tarea.proyecto):
            return True
        if "RECURSO" in codigos:
            recurso = getattr(usuario, "recurso", None)
            return recurso is not None and obj.recurso_id == recurso.id
        return False


def resolver_recurso_para(usuario, tarea, recurso_id):
    """A nombre de quién registra `usuario` tiempo sobre `tarea` (o lo rechaza)."""
    codigos = codigos_roles_de(usuario)
    propio = getattr(usuario, "recurso", None)

    gestiona = bool(codigos & {"ADMIN", "PMO"}) or (
        "LIDER" in codigos and _es_gestor_del_proyecto(usuario, tarea.proyecto)
    )
    if gestiona:
        if recurso_id:
            recurso = Recurso.objects.filter(pk=recurso_id, activo=True).first()
            if recurso is None:
                raise ValidationError({"recurso": ["El recurso no existe."]})
            return recurso
        if propio is None:
            raise ValidationError({"recurso": ["Indique el recurso al que se le registra."]})
        return propio

    if "RECURSO" in codigos:
        if propio is None:
            raise PermissionDenied("Su usuario no tiene un recurso asociado.")
        if recurso_id and str(recurso_id) != str(propio.id):
            raise PermissionDenied("Solo puede registrar tiempo a su propio nombre.")
        if tarea.responsable_id != propio.id:
            raise PermissionDenied(
                "Solo puede registrar tiempo en tareas donde usted es el responsable."
            )
        return propio
    raise PermissionDenied("No tiene permiso para registrar tiempo en esta tarea.")


class RegistroTrabajoViewSet(MixinAlcancePorRol, ViewSetBase):
    """Tiempo registrado sobre las tareas («log work», fase 17). Se consolida en un registro de
    ejecución diario que sigue el flujo normal de aprobación."""

    serializer_lectura_class = RegistroTrabajoSerializer
    serializer_escritura_class = RegistroTrabajoSerializer
    permission_classes = [PermisoRegistroTrabajo]
    filterset_class = FiltroRegistroTrabajo
    ordering_fields = ["fecha", "horas", "creado_en"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = RegistroTrabajo.objects.filter(activo=True).select_related(
            "tarea", "tarea__proyecto", "recurso", "registro"
        )
        queryset = self.filtrar_por_rol(queryset)
        codigos = codigos_roles_de(self.request.user)
        if "RECURSO" in codigos and not codigos & {"ADMIN", "PMO", "LIDER", "CONSULTA"}:
            # Un recurso ve su propio tiempo, no el de sus compañeros de proyecto.
            recurso = getattr(self.request.user, "recurso", None)
            queryset = queryset.filter(recurso=recurso) if recurso else queryset.none()
        return queryset

    def _resolver_recurso(self, request, tarea, recurso_id):
        return resolver_recurso_para(request.user, tarea, recurso_id)

    @extend_schema(
        request=RegistroTrabajoEntradaSerializer,
        responses={201: RegistroTrabajoSerializer},
        summary="Registra tiempo sobre una tarea",
    )
    def create(self, request, *args, **kwargs):
        entrada = RegistroTrabajoEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        tarea = (
            Tarea.objects.select_related("proyecto").filter(pk=datos["tarea"], activo=True).first()
        )
        if tarea is None:
            raise ValidationError({"tarea": ["La tarea no existe."]})
        recurso = self._resolver_recurso(request, tarea, datos["recurso"])
        trabajo, advertencias = registrar_trabajo(
            tarea,
            recurso,
            datos["fecha"],
            datos["horas"],
            request.user,
            comentario=datos["comentario"],
            hora_inicio=datos["hora_inicio"],
            horas_restantes=datos["horas_restantes"],
            origen=datos["origen"],
        )
        respuesta = dict(RegistroTrabajoSerializer(trabajo).data)
        respuesta["advertencias"] = advertencias
        return Response(respuesta, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=RegistroTrabajoCambioSerializer,
        responses={200: RegistroTrabajoSerializer},
        summary="Cambia horas, comentario u hora de inicio de un tiempo aún abierto",
    )
    def partial_update(self, request, *args, **kwargs):
        trabajo = self.get_object()
        entrada = RegistroTrabajoCambioSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        trabajo, advertencias = actualizar_trabajo(
            trabajo,
            request.user,
            horas=datos.get("horas"),
            comentario=datos.get("comentario"),
            hora_inicio=datos.get("hora_inicio"),
            cambiar_hora_inicio="hora_inicio" in datos,
            horas_restantes=datos.get("horas_restantes"),
        )
        respuesta = dict(RegistroTrabajoSerializer(trabajo).data)
        respuesta["advertencias"] = advertencias
        return Response(respuesta)

    def perform_destroy(self, instance):
        eliminar_trabajo(instance, self.request.user)

    @extend_schema(
        request=EnviarTrabajosSerializer,
        summary="Envía a aprobación el tiempo abierto del recurso (por fechas y proyecto)",
    )
    @action(detail=False, methods=["post"], url_path="enviar")
    def enviar(self, request):
        entrada = EnviarTrabajosSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        recurso = getattr(request.user, "recurso", None)
        if recurso is None:
            raise ValidationError({"recurso": ["Su usuario no tiene un recurso asociado."]})
        enviados = enviar_pendientes(
            recurso,
            request.user,
            desde=datos.get("desde"),
            hasta=datos.get("hasta"),
            proyecto=datos.get("proyecto"),
        )
        return Response({"enviados": len(enviados), "registros": [str(r.id) for r in enviados]})


class CronometroSerializer(serializers.Serializer):
    tarea = serializers.UUIDField()


class CronometroView(APIView):
    """`GET`: el cronómetro del usuario (o `null`). `POST`: lo inicia. `DELETE`: lo descarta."""

    permission_classes = [PermisoRegistroTrabajo]

    @extend_schema(summary="Cronómetro en marcha del usuario", responses={200: {"type": "object"}})
    def get(self, request):
        recurso = getattr(request.user, "recurso", None)
        cronometro = servicio_cronometro.activo(recurso) if recurso else None
        return Response(
            {"cronometro": servicio_cronometro.descripcion(cronometro) if cronometro else None}
        )

    @extend_schema(
        summary="Inicia el cronómetro sobre una tarea",
        request=CronometroSerializer,
        responses={201: {"type": "object"}},
    )
    def post(self, request):
        entrada = CronometroSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        tarea = (
            Tarea.objects.select_related("proyecto")
            .filter(pk=entrada.validated_data["tarea"], activo=True)
            .first()
        )
        if tarea is None:
            raise ValidationError({"tarea": ["La tarea no existe."]})
        recurso = resolver_recurso_para(request.user, tarea, None)
        cronometro = servicio_cronometro.iniciar(recurso, tarea, request.user)
        return Response(
            {"cronometro": servicio_cronometro.descripcion(cronometro)},
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(summary="Descarta el cronómetro sin registrar tiempo", responses={204: None})
    def delete(self, request):
        recurso = getattr(request.user, "recurso", None)
        if recurso is not None:
            servicio_cronometro.descartar(recurso)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CronometroDetenerView(APIView):
    permission_classes = [PermisoRegistroTrabajo]

    @extend_schema(
        summary="Detiene el cronómetro y devuelve el tiempo medido",
        request=None,
        responses={200: {"type": "object"}},
    )
    def post(self, request):
        recurso = servicio_cronometro.exigir_recurso(request.user)
        return Response(servicio_cronometro.detener(recurso))


class TiempoTrabajadoView(MixinAlcancePorRol, APIView):
    """Horas trabajadas por día y recurso, con las actividades de cada día (pestaña «Métricas»).

    Quien gestiona el proyecto (ADMIN, PMO, CONSULTA, el gerente o el líder técnico) ve a todo el
    equipo y puede filtrar por recurso. Un RECURSO solo ve su propio tiempo, aunque pida otro."""

    @extend_schema(
        summary="Tiempo trabajado por día y actividad de un proyecto",
        parameters=[
            OpenApiParameter("desde", str, OpenApiParameter.QUERY, description="AAAA-MM-DD."),
            OpenApiParameter("hasta", str, OpenApiParameter.QUERY, description="AAAA-MM-DD."),
            OpenApiParameter("recurso", str, OpenApiParameter.QUERY, description="Id de recurso."),
        ],
        responses={200: {"type": "object"}},
    )
    def get(self, request, proyecto_id):
        from apps.proyectos.models import Proyecto

        proyecto = self.filtrar_por_rol(
            Proyecto.objects.filter(pk=proyecto_id, activo=True)
        ).first()
        if proyecto is None:
            raise NotFound("El proyecto no existe.")

        usuario = request.user
        codigos = codigos_roles_de(usuario)
        ve_todo = bool(codigos & ROLES_ALCANCE_TOTAL) or _es_gestor_del_proyecto(usuario, proyecto)
        desde, hasta = servicio_reporte_tiempo.interpretar_rango(
            request.query_params.get("desde"),
            request.query_params.get("hasta"),
            datetime.date.today(),
        )

        if ve_todo:
            recurso_id = request.query_params.get("recurso") or None
            if recurso_id and not Recurso.objects.filter(pk=recurso_id).exists():
                raise ValidationError({"recurso": ["El recurso no existe."]})
            recursos = servicio_reporte_tiempo.recursos_del_rango(proyecto, desde, hasta)
        else:
            propio = getattr(usuario, "recurso", None)
            if propio is None:
                raise PermissionDenied("Su usuario no tiene un recurso asociado.")
            recurso_id = str(propio.id)
            recursos = [{"id": recurso_id, "nombre": propio.nombre}]

        datos = servicio_reporte_tiempo.reporte(proyecto, desde, hasta, recurso_id=recurso_id)
        datos["puede_filtrar_recurso"] = ve_todo
        datos["recurso_aplicado"] = recurso_id
        datos["recursos"] = recursos
        return Response(datos)
