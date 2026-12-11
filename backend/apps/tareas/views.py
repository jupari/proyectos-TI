from django.db.models import Q
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.mixins import MixinAlcancePorRol
from apps.core.roles import codigos_roles_de, resolver_proyecto_de_instancia
from apps.core.views import ViewSetBase
from apps.proyectos.models import Proyecto

from . import actividad as hilo
from . import metricas as servicio_metricas
from . import sprints as servicio_sprints
from .filters import FiltroDependenciaTarea, FiltroTarea
from .models import DependenciaTarea, Sprint, Tarea
from .serializers import (
    AsignarSprintSerializer,
    DependenciaTareaSerializer,
    MoverTarjetaSerializer,
    ReordenarSerializer,
    SprintCambioSerializer,
    SprintCerrarSerializer,
    SprintCrearSerializer,
    TableroConfiguracionSerializer,
    TareaDetalleSerializer,
    TareaEscrituraSerializer,
    TareaListaSerializer,
)
from .services import cambiar_estado_tarea, fechas_sugeridas
from .tablero import armar_tablero, configuracion, configurar_tablero, mover_tarjeta

ACCIONES_DE_COMENTARIOS = {"comentarios", "comentario", "actividad"}


class PermisoTarea(BasePermission):
    """ADMIN: todo. PMO: todo salvo borrar. LIDER: todo en sus proyectos
    (gerente/líder técnico) salvo borrar. RECURSO: solo sobre tareas donde
    es `responsable`; no puede borrar. La lectura (`list`/`retrieve`) no se
    restringe aquí a nivel de objeto porque el alcance ya lo acota
    `MixinAlcancePorRol`; "no reasignar el responsable a otro" se valida en
    `TareaEscrituraSerializer`, porque depende del cuerpo enviado, no solo
    del objeto."""

    def has_permission(self, request, view):
        codigos = codigos_roles_de(request.user)
        if getattr(view, "action", None) in ACCIONES_DE_COMENTARIOS:
            return bool(request.user and request.user.is_authenticated)
        if "ADMIN" in codigos:
            return True
        if request.method == "DELETE":
            return False
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if view.action != "create":
            return bool(codigos & {"PMO", "LIDER", "RECURSO"})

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
            # Un recurso solo crea actividades en proyectos donde tiene una asignación activa.
            proyecto_id = request.data.get("proyecto")
            recurso = getattr(request.user, "recurso", None)
            if not proyecto_id or recurso is None:
                return True  # datos incompletos: el serializer lo rechaza
            from apps.recursos.models import AsignacionRecurso

            return AsignacionRecurso.objects.filter(
                proyecto_id=proyecto_id, recurso=recurso, activo=True
            ).exists()
        return False

    def has_object_permission(self, request, view, obj):
        codigos = codigos_roles_de(request.user)
        if getattr(view, "action", None) in ACCIONES_DE_COMENTARIOS:
            return True  # quién comenta, edita o elimina lo decide `actividad.py`
        if "ADMIN" in codigos:
            return True
        if request.method == "DELETE":
            return False
        if request.method in SAFE_METHODS:
            return True
        if "PMO" in codigos:
            return True
        if "LIDER" in codigos:
            proyecto = resolver_proyecto_de_instancia(obj)
            usuario = request.user
            return proyecto is not None and (
                proyecto.gerente_id == usuario.id or proyecto.lider_tecnico_id == usuario.id
            )
        if "RECURSO" in codigos:
            recurso = getattr(request.user, "recurso", None)
            return recurso is not None and obj.responsable_id == recurso.id
        return False


class PermisoDependenciaTarea(BasePermission):
    """Mismo espíritu que `PermisoTarea`, pero el objeto no tiene
    `proyecto`/`responsable` directos: se resuelven desde `tarea_origen`
    (su `RUTA_A_PROYECTO` es `tarea_origen.proyecto`)."""

    def has_permission(self, request, view):
        codigos = codigos_roles_de(request.user)
        if codigos & {"ADMIN", "PMO"}:
            return True
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        if view.action != "create":
            return bool(codigos & {"LIDER", "RECURSO"})

        origen = Tarea.objects.filter(pk=request.data.get("tarea_origen")).select_related(
            "proyecto"
        ).first()
        if origen is None:
            return True  # datos incompletos: el serializer los rechaza

        if "LIDER" in codigos:
            usuario = request.user
            return (
                origen.proyecto.gerente_id == usuario.id
                or origen.proyecto.lider_tecnico_id == usuario.id
            )
        if "RECURSO" in codigos:
            recurso = getattr(request.user, "recurso", None)
            return recurso is not None and origen.responsable_id == recurso.id
        return False

    def has_object_permission(self, request, view, obj):
        codigos = codigos_roles_de(request.user)
        if codigos & {"ADMIN", "PMO"}:
            return True
        if request.method in SAFE_METHODS:
            return True
        if "LIDER" in codigos:
            proyecto = obj.tarea_origen.proyecto
            usuario = request.user
            return proyecto.gerente_id == usuario.id or proyecto.lider_tecnico_id == usuario.id
        if "RECURSO" in codigos:
            recurso = getattr(request.user, "recurso", None)
            return recurso is not None and (
                obj.tarea_origen.responsable_id == recurso.id
                or obj.tarea_destino.responsable_id == recurso.id
            )
        return False


class TareaViewSet(MixinAlcancePorRol, ViewSetBase):
    serializer_lectura_class = TareaListaSerializer
    serializer_escritura_class = TareaEscrituraSerializer
    permission_classes = [PermisoTarea]
    filterset_class = FiltroTarea
    search_fields = ["codigo", "nombre"]
    ordering_fields = ["orden", "fecha_inicio_plan", "fecha_fin_plan", "prioridad", "codigo"]

    def get_queryset(self):
        queryset = Tarea.objects.select_related(
            "proyecto", "fase", "responsable", "tarea_padre", "sprint"
        )
        if self.request.query_params.get("activo") != "false":
            queryset = queryset.filter(activo=True)
        if self.action == "retrieve":
            queryset = queryset.prefetch_related(
                "subtareas__responsable",
                "dependencias_entrantes__tarea_origen",
                "dependencias_salientes__tarea_destino",
            )
        return self.filtrar_por_rol(queryset)

    def get_serializer_class(self):
        if self.action == "retrieve":
            return TareaDetalleSerializer
        return super().get_serializer_class()

    @extend_schema(
        summary="Cambia el estado de la tarea",
        description="Aplica las precondiciones por estado de "
        "docs/plan/fase-07-tareas-programacion.md §7.1 y registra el cambio en la bitácora.",
        request={
            "application/json": {
                "type": "object",
                "properties": {
                    "estado": {"type": "string"},
                    "fecha_inicio_real": {"type": "string", "format": "date"},
                    "fecha_fin_real": {"type": "string", "format": "date"},
                    "nota": {"type": "string"},
                },
                "required": ["estado"],
            }
        },
        responses=TareaDetalleSerializer,
    )
    @action(detail=True, methods=["post"], url_path="cambiar-estado")
    def cambiar_estado_action(self, request, pk=None):
        tarea = self.get_object()
        estado_nuevo = request.data.get("estado")
        if not estado_nuevo:
            raise ValidationError({"estado": ["Este campo es obligatorio."]})

        cambiar_estado_tarea(
            tarea,
            estado_nuevo,
            request.user,
            fecha_inicio_real=parse_date(request.data.get("fecha_inicio_real") or ""),
            fecha_fin_real=parse_date(request.data.get("fecha_fin_real") or ""),
            nota=request.data.get("nota"),
        )
        tarea.refresh_from_db()
        serializer = TareaDetalleSerializer(tarea, context=self.get_serializer_context())
        return Response(serializer.data)

    @extend_schema(
        summary="Mueve una tarjeta del tablero a otra columna o posición",
        description="Si la columna equivale a otro estado, cambia el estado de la tarea. "
        "Respeta el límite WIP; las tareas de Jira no se mueven aquí.",
        request=MoverTarjetaSerializer,
        responses={200: {"type": "object"}},
    )
    @action(detail=True, methods=["post"], url_path="mover")
    def mover(self, request, pk=None):
        tarea = self.get_object()
        entrada = MoverTarjetaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        tarjeta = mover_tarjeta(
            tarea,
            datos["columna"],
            request.user,
            posicion=datos.get("posicion"),
            actualizado_en=datos.get("actualizado_en"),
            nota=datos.get("nota"),
        )
        return Response(tarjeta)

    @extend_schema(
        summary="Comentarios de una tarea (GET) o nuevo comentario (POST)",
        responses={200: {"type": "array", "items": {"type": "object"}}},
    )
    @action(detail=True, methods=["get", "post"], url_path="comentarios")
    def comentarios(self, request, pk=None):
        tarea = self.get_object()
        if request.method == "POST":
            comentario = hilo.crear_comentario(tarea, request.user, request.data.get("texto"))
            return Response(comentario, status=201)
        return Response(hilo.listar_comentarios(tarea, request.user))

    @extend_schema(
        summary="Edita (PATCH) o elimina (DELETE) un comentario de la tarea",
        parameters=[OpenApiParameter("comentario_id", str, OpenApiParameter.PATH)],
        responses={200: {"type": "object"}},
    )
    @action(
        detail=True,
        methods=["patch", "delete"],
        url_path=r"comentarios/(?P<comentario_id>[^/.]+)",
        url_name="comentario",
    )
    def comentario(self, request, pk=None, comentario_id=None):
        tarea = self.get_object()
        comentario = hilo.obtener_comentario(tarea, comentario_id)
        if request.method == "DELETE":
            hilo.eliminar_comentario(comentario, request.user)
            return Response(status=204)
        return Response(hilo.editar_comentario(comentario, request.user, request.data.get("texto")))

    @extend_schema(
        summary="Hilo de actividad de la tarea",
        description="Comentarios, tiempo registrado y cambios, del más reciente al más antiguo.",
        responses={200: {"type": "array", "items": {"type": "object"}}},
    )
    @action(detail=True, methods=["get"], url_path="actividad")
    def actividad(self, request, pk=None):
        return Response(hilo.actividad(self.get_object(), request.user))

    @extend_schema(
        summary="Árbol de tareas de un proyecto",
        description="Jerarquía completa anidada en una sola consulta (docs/api-contrato.md §5).",
        parameters=[OpenApiParameter("proyecto", str, required=True)],
        responses={200: {"type": "array", "items": {"type": "object"}}},
    )
    @action(detail=False, methods=["get"])
    def arbol(self, request):
        proyecto_id = request.query_params.get("proyecto")
        if not proyecto_id:
            raise ValidationError({"proyecto": ["Debe indicar ?proyecto=."]})

        tareas = list(
            self.filtrar_por_rol(Tarea.objects.filter(activo=True, proyecto_id=proyecto_id))
            .select_related("responsable")
            .order_by("orden", "codigo")
        )
        por_padre: dict = {}
        for tarea in tareas:
            por_padre.setdefault(tarea.tarea_padre_id, []).append(tarea)

        def construir(tarea):
            return {
                "id": str(tarea.id),
                "codigo": tarea.codigo,
                "nombre": tarea.nombre,
                "tipo": tarea.tipo,
                "estado": tarea.estado,
                "prioridad": tarea.prioridad,
                "responsable": str(tarea.responsable_id) if tarea.responsable_id else None,
                "responsable_nombre": tarea.responsable.nombre if tarea.responsable_id else None,
                "fecha_inicio_plan": tarea.fecha_inicio_plan.isoformat(),
                "fecha_fin_plan": tarea.fecha_fin_plan.isoformat(),
                "horas_estimadas": str(tarea.horas_estimadas),
                "horas_ejecutadas": str(tarea.horas_ejecutadas),
                "avance": str(tarea.avance),
                "orden": tarea.orden,
                "subtareas": [construir(hija) for hija in por_padre.get(tarea.id, [])],
            }

        return Response([construir(raiz) for raiz in por_padre.get(None, [])])

    @extend_schema(
        summary="Fechas sugeridas según dependencias FI",
        description="Sugerencia, no se impone (docs/plan/fase-07-tareas-programacion.md §7.1).",
        responses={200: {"type": "object"}},
    )
    @action(detail=True, methods=["get"], url_path="fechas-sugeridas")
    def fechas_sugeridas_action(self, request, pk=None):
        tarea = self.get_object()
        resultado = fechas_sugeridas(tarea)
        return Response(
            {
                "fecha_inicio_sugerida": (
                    resultado["fecha_inicio_sugerida"].isoformat()
                    if resultado["fecha_inicio_sugerida"]
                    else None
                ),
                "fecha_fin_sugerida": (
                    resultado["fecha_fin_sugerida"].isoformat()
                    if resultado["fecha_fin_sugerida"]
                    else None
                ),
            }
        )


class DependenciaTareaViewSet(MixinAlcancePorRol, ViewSetBase):
    serializer_lectura_class = DependenciaTareaSerializer
    serializer_escritura_class = DependenciaTareaSerializer
    permission_classes = [PermisoDependenciaTarea]
    filterset_class = FiltroDependenciaTarea
    ordering_fields = ["tarea_origen", "tarea_destino"]

    def get_queryset(self):
        queryset = DependenciaTarea.objects.select_related(
            "tarea_origen__proyecto", "tarea_destino__proyecto"
        )
        if self.request.query_params.get("activo") != "false":
            queryset = queryset.filter(activo=True)
        return self.filtrar_por_rol(queryset)



# Un id que no existe: «mis tareas» de un usuario sin recurso no devuelve nada.
SIN_RECURSO = "00000000-0000-0000-0000-000000000000"


def _es_gestor(usuario, proyecto):
    return proyecto.gerente_id == usuario.id or proyecto.lider_tecnico_id == usuario.id


class _TableroBase(MixinAlcancePorRol, APIView):
    """Resuelve el proyecto respetando el alcance del usuario (404 si no lo ve)."""

    def _proyecto(self, proyecto_id):
        visibles = self.filtrar_por_rol(Proyecto.objects.filter(pk=proyecto_id, activo=True))
        proyecto = visibles.first()
        if proyecto is None:
            raise NotFound("El proyecto no existe.")
        return proyecto


class TableroProyectoView(_TableroBase):
    """`GET`: configuración y columnas. `PUT`: la cambia (ADMIN, PMO o gestor del proyecto)."""

    @extend_schema(
        summary="Configuración del tablero de un proyecto", responses={200: {"type": "object"}}
    )
    def get(self, request, proyecto_id):
        return Response(configuracion(self._proyecto(proyecto_id)))

    @extend_schema(
        summary="Cambia el tipo de tablero, la jornada y las columnas",
        request=TableroConfiguracionSerializer,
        responses={200: {"type": "object"}},
    )
    def put(self, request, proyecto_id):
        proyecto = self._proyecto(proyecto_id)
        codigos = codigos_roles_de(request.user)
        es_gestor = "LIDER" in codigos and _es_gestor(request.user, proyecto)
        if not (codigos & {"ADMIN", "PMO"} or es_gestor):
            raise PermissionDenied("Solo la PMO o el gerente del proyecto configuran el tablero.")
        entrada = TableroConfiguracionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        columnas = datos.get("columnas")
        resultado = configurar_tablero(
            proyecto,
            request.user,
            tipo=datos.get("tipo"),
            duracion_sprint_dias=datos.get("duracion_sprint_dias"),
            horas_por_jornada=datos.get("horas_por_jornada"),
            columnas=(
                [
                    {**c, "id": str(c["id"]) if c.get("id") else None}
                    for c in columnas
                ]
                if columnas is not None
                else None
            ),
        )
        return Response(resultado)


class TableroTarjetasView(_TableroBase):
    """Tarjetas del tablero agrupadas por columna, con filtros rápidos."""

    @extend_schema(
        summary="Tarjetas del tablero de un proyecto, por columna",
        parameters=[
            OpenApiParameter("sprint", str, description="activo | backlog | todos | id"),
            OpenApiParameter("responsable", str),
            OpenApiParameter("epica", str),
            OpenApiParameter("tipo", str),
            OpenApiParameter("q", str),
            OpenApiParameter("mis_tareas", bool),
        ],
        responses={200: {"type": "object"}},
    )
    def get(self, request, proyecto_id):
        proyecto = self._proyecto(proyecto_id)
        parametros = request.query_params
        filtros = {
            "responsable": parametros.get("responsable"),
            "epica": parametros.get("epica"),
            "tipo": parametros.get("tipo"),
            "q": parametros.get("q"),
        }
        if parametros.get("mis_tareas") in ("1", "true", "True"):
            recurso = getattr(request.user, "recurso", None)
            filtros["responsable"] = str(recurso.id) if recurso else SIN_RECURSO
        alcance = self.filtrar_por_rol(Tarea.objects.filter(proyecto=proyecto, activo=True))
        datos = armar_tablero(proyecto, alcance, sprint=parametros.get("sprint"), filtros=filtros)
        recurso = getattr(request.user, "recurso", None)
        datos["mi_recurso"] = (
            {"id": str(recurso.id), "nombre": recurso.nombre} if recurso is not None else None
        )
        return Response(datos)


# --- sprints y backlog (fase 17, fase 7) -------------------------------------------------


def _exigir_gestor(request, proyecto):
    codigos = codigos_roles_de(request.user)
    es_gestor = "LIDER" in codigos and _es_gestor(request.user, proyecto)
    if not (codigos & {"ADMIN", "PMO"} or es_gestor):
        raise PermissionDenied("Solo la PMO o el gerente del proyecto gestionan los sprints.")


class _SprintBase(_TableroBase):
    def _tareas_del_proyecto(self, proyecto):
        return self.filtrar_por_rol(Tarea.objects.filter(proyecto=proyecto, activo=True))

    def _sprint(self, sprint_id, *, gestionar=True):
        sprint = Sprint.objects.select_related("proyecto").filter(pk=sprint_id, activo=True).first()
        if sprint is None:
            raise NotFound("El sprint no existe.")
        proyecto = self._proyecto(sprint.proyecto_id)  # 404 si no ve el proyecto
        if gestionar:
            _exigir_gestor(self.request, proyecto)
        return sprint


class BacklogView(_SprintBase):
    @extend_schema(
        summary="Sprints sin cerrar y backlog de un proyecto",
        responses={200: {"type": "object"}},
    )
    def get(self, request, proyecto_id):
        proyecto = self._proyecto(proyecto_id)
        return Response(
            servicio_sprints.armar_backlog(proyecto, self._tareas_del_proyecto(proyecto))
        )


class BacklogReordenarView(_SprintBase):
    @extend_schema(
        summary="Fija el orden de las tareas indicadas",
        request=ReordenarSerializer,
        responses={200: {"type": "object"}},
    )
    def post(self, request, proyecto_id):
        proyecto = self._proyecto(proyecto_id)
        _exigir_gestor(request, proyecto)
        entrada = ReordenarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        total = servicio_sprints.reordenar(
            entrada.validated_data["tareas"], self._tareas_del_proyecto(proyecto), request.user
        )
        return Response({"ordenadas": total})


class SprintsProyectoView(_SprintBase):
    @extend_schema(
        summary="Todos los sprints del proyecto",
        responses={200: {"type": "array", "items": {"type": "object"}}},
    )
    def get(self, request, proyecto_id):
        return Response(servicio_sprints.listar_sprints(self._proyecto(proyecto_id)))

    @extend_schema(
        summary="Crea un sprint",
        request=SprintCrearSerializer,
        responses={201: {"type": "object"}},
    )
    def post(self, request, proyecto_id):
        proyecto = self._proyecto(proyecto_id)
        _exigir_gestor(request, proyecto)
        entrada = SprintCrearSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        sprint = servicio_sprints.crear_sprint(proyecto, request.user, **entrada.validated_data)
        return Response(sprint, status=201)


class SprintAsignarView(_SprintBase):
    @extend_schema(
        summary="Asigna tareas a un sprint, o las devuelve al backlog si `sprint` es nulo",
        request=AsignarSprintSerializer,
        responses={200: {"type": "object"}},
    )
    def post(self, request, proyecto_id):
        proyecto = self._proyecto(proyecto_id)
        _exigir_gestor(request, proyecto)
        entrada = AsignarSprintSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        ids = set(datos["tareas"])
        tareas = list(
            self._tareas_del_proyecto(proyecto).filter(pk__in=ids).select_related("sprint")
        )
        if len(tareas) != len(ids):
            raise NotFound("Alguna tarea no existe en este proyecto.")
        sprint = None
        if datos["sprint"]:
            sprint = Sprint.objects.filter(
                pk=datos["sprint"], proyecto=proyecto, activo=True
            ).first()
            if sprint is None:
                raise NotFound("El sprint no existe en este proyecto.")
        total = servicio_sprints.asignar_a_sprint(proyecto, tareas, sprint, request.user)
        return Response({"asignadas": total})


class SprintDetalleView(_SprintBase):
    @extend_schema(
        summary="Cambia nombre, fechas o meta de un sprint creado en la aplicación",
        request=SprintCambioSerializer,
        responses={200: {"type": "object"}},
    )
    def patch(self, request, sprint_id):
        sprint = self._sprint(sprint_id)
        entrada = SprintCambioSerializer(data=request.data, partial=True)
        entrada.is_valid(raise_exception=True)
        return Response(
            servicio_sprints.editar_sprint(sprint, request.user, dict(entrada.validated_data))
        )

    @extend_schema(summary="Elimina un sprint que no ha empezado", responses={204: None})
    def delete(self, request, sprint_id):
        servicio_sprints.eliminar_sprint(self._sprint(sprint_id), request.user)
        return Response(status=204)


class SprintIniciarView(_SprintBase):
    @extend_schema(summary="Inicia el sprint", request=None, responses={200: {"type": "object"}})
    def post(self, request, sprint_id):
        return Response(servicio_sprints.iniciar_sprint(self._sprint(sprint_id), request.user))


class SprintCerrarView(_SprintBase):
    @extend_schema(
        summary="Cierra el sprint; lo no terminado vuelve al backlog o pasa a otro sprint",
        request=SprintCerrarSerializer,
        responses={200: {"type": "object"}},
    )
    def post(self, request, sprint_id):
        sprint = self._sprint(sprint_id)
        entrada = SprintCerrarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        destino = None
        if entrada.validated_data["destino"]:
            destino = Sprint.objects.filter(
                pk=entrada.validated_data["destino"], proyecto=sprint.proyecto, activo=True
            ).first()
            if destino is None:
                raise NotFound("El sprint de destino no existe en este proyecto.")
        return Response(servicio_sprints.cerrar_sprint(sprint, request.user, destino=destino))


class BurndownSprintView(_SprintBase):
    @extend_schema(
        summary="Burndown de un sprint: horas que faltan por día frente a la línea ideal",
        responses={200: {"type": "object"}},
    )
    def get(self, request, sprint_id):
        sprint = self._sprint(sprint_id, gestionar=False)
        tareas = self._tareas_del_proyecto(sprint.proyecto)
        return Response(servicio_metricas.burndown(sprint, tareas))


_PARAMETRO_DIAS = OpenApiParameter(
    "dias", int, OpenApiParameter.QUERY, description="Ventana en días (7 a 180)."
)


class VelocidadView(_SprintBase):
    @extend_schema(
        summary="Velocidad: horas completadas por sprint (últimos cerrados y el en curso)",
        responses={200: {"type": "object"}},
    )
    def get(self, request, proyecto_id):
        proyecto = self._proyecto(proyecto_id)
        return Response(servicio_metricas.velocidad(proyecto, self._tareas_del_proyecto(proyecto)))


class FlujoAcumuladoView(_SprintBase):
    @extend_schema(
        summary="Flujo acumulado: tareas por estado en cada día",
        parameters=[_PARAMETRO_DIAS],
        responses={200: {"type": "object"}},
    )
    def get(self, request, proyecto_id):
        proyecto = self._proyecto(proyecto_id)
        dias = servicio_metricas.acotar_dias(request.query_params.get("dias"), 30)
        return Response(
            servicio_metricas.flujo_acumulado(proyecto, self._tareas_del_proyecto(proyecto), dias)
        )


class TiempoCicloView(_SprintBase):
    @extend_schema(
        summary="Tiempo de ciclo de las tareas completadas y tiempo en cada estado",
        parameters=[_PARAMETRO_DIAS],
        responses={200: {"type": "object"}},
    )
    def get(self, request, proyecto_id):
        proyecto = self._proyecto(proyecto_id)
        dias = servicio_metricas.acotar_dias(request.query_params.get("dias"), 90)
        return Response(
            servicio_metricas.tiempo_ciclo(proyecto, self._tareas_del_proyecto(proyecto), dias)
        )
