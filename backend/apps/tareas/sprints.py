"""Sprints y backlog de un proyecto Scrum (docs/plan/fase-17, fase 7).

* Los sprints con `origen=JIRA` los trae la importación y son de solo lectura; los de
  `origen=APLICACION` se crean, inician y cierran desde el tablero.
* Backlog = tareas del proyecto sin sprint y sin terminar. Una tarjeta es una tarea hoja, igual
  que en el tablero.
* Las tareas importadas de Jira (`clave_jira`) no se asignan aquí: Jira manda en su sprint.
"""

import datetime

from django.db import transaction
from django.db.models import Count, Q, Sum

from apps.core.choices import EstadoSprint, OrigenSprint, TipoEvento, TipoTablero
from apps.core.exceptions import ErrorReglaNegocio
from apps.core.services import registrar_evento

from .models import Sprint, Tarea
from .services import ESTADOS_TERMINALES_TAREA, asegurar_tablero
from .tablero import _resumen_sprint, _tareas_hoja, _tarjeta, configuracion

MAX_NOMBRE = 200


def _resumen(sprint: Sprint) -> dict:
    datos = _resumen_sprint(sprint)
    datos.update(
        {
            "origen": sprint.origen,
            "fecha_cierre": sprint.fecha_cierre.isoformat() if sprint.fecha_cierre else None,
            "horas_comprometidas": (
                str(sprint.horas_comprometidas) if sprint.horas_comprometidas is not None else None
            ),
            # Solo los sprints creados aquí y sin cerrar se pueden modificar.
            "editable": sprint.origen == OrigenSprint.APLICACION
            and sprint.estado != EstadoSprint.CERRADO,
        }
    )
    return datos


def _exigir_editable(sprint: Sprint) -> None:
    if sprint.origen != OrigenSprint.APLICACION:
        raise ErrorReglaNegocio("Este sprint viene de Jira y se gestiona en Jira.")
    if sprint.estado == EstadoSprint.CERRADO:
        raise ErrorReglaNegocio("El sprint ya está cerrado.")


def _validar_fechas(inicio, fin) -> None:
    if inicio and fin and fin < inicio:
        raise ErrorReglaNegocio("La fecha de fin del sprint no puede ser anterior a la de inicio.")


def _validar_nombre(proyecto, nombre, excluir=None) -> str:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ErrorReglaNegocio("Escriba el nombre del sprint.")
    if len(nombre) > MAX_NOMBRE:
        raise ErrorReglaNegocio(f"El nombre no puede superar {MAX_NOMBRE} caracteres.")
    repetidos = Sprint.objects.filter(proyecto=proyecto, activo=True, nombre__iexact=nombre)
    if excluir is not None:
        repetidos = repetidos.exclude(pk=excluir.pk)
    if repetidos.exists():
        raise ErrorReglaNegocio("Ya hay un sprint con ese nombre en el proyecto.")
    return nombre


# --- consulta -----------------------------------------------------------------------------


def _con_totales(sprint: Sprint, tarjetas: list[dict]) -> dict:
    return {
        **_resumen(sprint),
        "total": len(tarjetas),
        "completadas": sum(1 for t in tarjetas if t["estado"] == "COMPLETADA"),
        "horas_estimadas": str(sum(float(t["horas_estimadas"]) for t in tarjetas)),
        "horas_ejecutadas": str(sum(float(t["horas_ejecutadas"]) for t in tarjetas)),
        "tareas": tarjetas,
    }


def armar_backlog(proyecto, queryset_tareas) -> dict:
    """Sprints sin cerrar (el activo primero) con sus tarjetas, y el backlog."""
    hoy = datetime.date.today()
    tareas = list(_tareas_hoja(proyecto).filter(pk__in=queryset_tareas.values("pk")))

    por_sprint: dict = {}
    backlog = []
    terminadas_sin_sprint = 0
    for tarea in tareas:
        if tarea.sprint_id:
            por_sprint.setdefault(tarea.sprint_id, []).append(_tarjeta(tarea, hoy))
        elif tarea.estado in ESTADOS_TERMINALES_TAREA:
            terminadas_sin_sprint += 1
        else:
            backlog.append(_tarjeta(tarea, hoy))

    sprints = (
        Sprint.objects.filter(proyecto=proyecto, activo=True)
        .exclude(estado=EstadoSprint.CERRADO)
        .order_by("estado", "fecha_inicio", "creado_en")
    )
    # `estado` ordena "ACTIVO" antes que "FUTURO" alfabéticamente.
    return {
        "tablero": configuracion(proyecto),
        "sprints": [_con_totales(s, por_sprint.get(s.id, [])) for s in sprints],
        "backlog": backlog,
        "terminadas_sin_sprint": terminadas_sin_sprint,
    }


def listar_sprints(proyecto) -> list[dict]:
    """Todos los sprints del proyecto (también los cerrados), con sus totales."""
    sprints = Sprint.objects.filter(proyecto=proyecto, activo=True).annotate(
        total=Count("tareas", filter=Q(tareas__activo=True)),
        completadas=Count("tareas", filter=Q(tareas__activo=True, tareas__estado="COMPLETADA")),
        horas=Sum("tareas__horas_estimadas", filter=Q(tareas__activo=True)),
    )
    return [
        {
            **_resumen(s),
            "total": s.total,
            "completadas": s.completadas,
            "horas_estimadas": str(s.horas or 0),
        }
        for s in sprints.order_by("-fecha_inicio", "-creado_en")
    ]


# --- cambios ------------------------------------------------------------------------------


def _auditar(sprint, usuario, descripcion, antes=None, despues=None):
    registrar_evento(
        tipo_evento=TipoEvento.ACTUALIZACION,
        entidad="Sprint",
        entidad_id=sprint.id,
        descripcion=descripcion,
        proyecto=sprint.proyecto,
        antes=antes,
        despues=despues,
        usuario=usuario,
    )


def crear_sprint(proyecto, usuario, *, nombre, fecha_inicio=None, fecha_fin=None, meta="") -> dict:
    if asegurar_tablero(proyecto).tipo != TipoTablero.SCRUM:
        raise ErrorReglaNegocio(
            "El tablero del proyecto no es Scrum: cámbielo antes de crear sprints."
        )
    nombre = _validar_nombre(proyecto, nombre)
    _validar_fechas(fecha_inicio, fecha_fin)
    sprint = Sprint.objects.create(
        proyecto=proyecto,
        nombre=nombre,
        origen=OrigenSprint.APLICACION,
        estado=EstadoSprint.FUTURO,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        meta=(meta or "").strip(),
        creado_por=usuario,
        actualizado_por=usuario,
    )
    return _resumen(sprint)


def editar_sprint(sprint, usuario, datos: dict) -> dict:
    _exigir_editable(sprint)
    if "nombre" in datos:
        sprint.nombre = _validar_nombre(sprint.proyecto, datos["nombre"], excluir=sprint)
    if "meta" in datos:
        sprint.meta = (datos["meta"] or "").strip()
    inicio = datos.get("fecha_inicio", sprint.fecha_inicio)
    fin = datos.get("fecha_fin", sprint.fecha_fin)
    _validar_fechas(inicio, fin)
    sprint.fecha_inicio, sprint.fecha_fin = inicio, fin
    sprint.actualizado_por = usuario
    sprint.save()
    return _resumen(sprint)


@transaction.atomic
def eliminar_sprint(sprint, usuario) -> None:
    _exigir_editable(sprint)
    if sprint.estado != EstadoSprint.FUTURO:
        raise ErrorReglaNegocio(
            "Solo se elimina un sprint que no ha empezado; ciérrelo en su lugar."
        )
    sprint.tareas.update(sprint=None)
    sprint.eliminar_logico(usuario)


@transaction.atomic
def iniciar_sprint(sprint, usuario) -> dict:
    _exigir_editable(sprint)
    if sprint.estado != EstadoSprint.FUTURO:
        raise ErrorReglaNegocio("El sprint ya está en curso.")
    activo = Sprint.objects.filter(
        proyecto=sprint.proyecto, activo=True, estado=EstadoSprint.ACTIVO
    ).first()
    if activo is not None:
        raise ErrorReglaNegocio(
            f"Ya hay un sprint activo («{activo.nombre}»). Ciérrelo antes de iniciar otro."
        )
    tareas = _tareas_hoja(sprint.proyecto).filter(sprint=sprint)
    if not tareas.exists():
        raise ErrorReglaNegocio("Agregue al menos una tarea al sprint antes de iniciarlo.")

    hoy = datetime.date.today()
    duracion = asegurar_tablero(sprint.proyecto).duracion_sprint_dias
    inicio = sprint.fecha_inicio or hoy
    fin = sprint.fecha_fin or inicio + datetime.timedelta(days=duracion)
    _validar_fechas(inicio, fin)
    comprometidas = tareas.aggregate(total=Sum("horas_estimadas"))["total"] or 0

    sprint.estado = EstadoSprint.ACTIVO
    sprint.fecha_inicio, sprint.fecha_fin = inicio, fin
    sprint.horas_comprometidas = comprometidas
    sprint.actualizado_por = usuario
    sprint.save()
    _auditar(
        sprint,
        usuario,
        f"Se inició el sprint «{sprint.nombre}» con {tareas.count()} tarea(s).",
        antes={"estado": EstadoSprint.FUTURO},
        despues={"estado": EstadoSprint.ACTIVO, "horas_comprometidas": str(comprometidas)},
    )
    return _resumen(sprint)


@transaction.atomic
def cerrar_sprint(sprint, usuario, *, destino=None) -> dict:
    """Cierra el sprint. Lo que no se terminó pasa al backlog (`destino=None`) o a otro sprint
    sin cerrar del mismo proyecto."""
    _exigir_editable(sprint)
    if sprint.estado != EstadoSprint.ACTIVO:
        raise ErrorReglaNegocio("Solo se cierra un sprint en curso.")
    if destino is not None:
        if destino.proyecto_id != sprint.proyecto_id or destino.pk == sprint.pk:
            raise ErrorReglaNegocio("El sprint de destino no es válido.")
        _exigir_editable(destino)

    pendientes = sprint.tareas.filter(activo=True).exclude(estado__in=ESTADOS_TERMINALES_TAREA)
    movidas = pendientes.count()
    pendientes.update(sprint=destino)
    completadas = sprint.tareas.filter(activo=True, estado="COMPLETADA").count()

    sprint.estado = EstadoSprint.CERRADO
    sprint.fecha_cierre = datetime.date.today()
    sprint.actualizado_por = usuario
    sprint.save()
    adonde = f"al sprint «{destino.nombre}»" if destino else "al backlog"
    _auditar(
        sprint,
        usuario,
        f"Se cerró el sprint «{sprint.nombre}»: {completadas} completada(s) y {movidas} "
        f"pendiente(s) que pasan {adonde}.",
        antes={"estado": EstadoSprint.ACTIVO},
        despues={"estado": EstadoSprint.CERRADO},
    )
    return {
        "sprint": _resumen(sprint),
        "completadas": completadas,
        "movidas": movidas,
        "destino": _resumen(destino) if destino else None,
    }


@transaction.atomic
def asignar_a_sprint(proyecto, tareas, sprint, usuario) -> int:
    """Pasa `tareas` (ya acotadas al alcance del usuario) a `sprint`, o al backlog si es `None`."""
    if sprint is not None:
        if sprint.proyecto_id != proyecto.id:
            raise ErrorReglaNegocio("El sprint no pertenece a este proyecto.")
        _exigir_editable(sprint)
    for tarea in tareas:
        if tarea.clave_jira:
            raise ErrorReglaNegocio(
                f"{tarea.codigo} viene de Jira: su sprint se cambia en Jira, no aquí."
            )
        if tarea.sprint_id and tarea.sprint.estado == EstadoSprint.CERRADO:
            raise ErrorReglaNegocio(f"{tarea.codigo} está en un sprint cerrado y no se mueve.")
        if sprint is not None and tarea.estado in ESTADOS_TERMINALES_TAREA:
            raise ErrorReglaNegocio(f"{tarea.codigo} ya está terminada y no entra a un sprint.")
        if tarea.sprint_id and tarea.sprint.origen != OrigenSprint.APLICACION:
            raise ErrorReglaNegocio(f"{tarea.codigo} está en un sprint de Jira.")
    ids = [t.pk for t in tareas]
    Tarea.objects.filter(pk__in=ids).update(sprint=sprint, actualizado_por=usuario)
    return len(ids)


@transaction.atomic
def reordenar(tareas_ids: list, queryset_tareas, usuario) -> int:
    """Fija el orden de las tareas indicadas (de arriba abajo) para el backlog y los sprints."""
    visibles = {t.pk: t for t in queryset_tareas.filter(pk__in=tareas_ids)}
    if len(visibles) != len(set(tareas_ids)):
        raise ErrorReglaNegocio("Alguna tarea no existe o no se puede ordenar.")
    for posicion, pk in enumerate(tareas_ids):
        Tarea.objects.filter(pk=pk).update(orden_tablero=posicion, actualizado_por=usuario)
    return len(tareas_ids)
