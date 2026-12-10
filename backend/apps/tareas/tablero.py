"""Tablero ágil de un proyecto (docs/plan/fase-17-*.md): tarjetas por columna, mover tarjetas y
configurar las columnas.

Reglas de diseño:

* Una **tarjeta** es una tarea «hoja» (sin subtareas activas); la tarea padre aparece en la
  tarjeta como contexto (`padre`). Así el trabajo importado de Jira (historia → tareas) y el
  creado aquí se ven igual.
* Una columna equivale a un `EstadoTarea`. La columna de una tarea es la guardada en
  `Tarea.columna` solo si sigue activa y coincide con su estado; si no, la primera columna activa
  de ese estado (porque el estado también cambia desde otras pantallas o desde Jira).
* Las tareas importadas de Jira (`clave_jira`) no se mueven aquí: Jira manda en su estado.
"""

import datetime

from django.db import transaction
from django.db.models import Count, Q
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import ValidationError

from apps.core.choices import EstadoSprint, EstadoTarea, TipoTablero
from apps.core.exceptions import ErrorConflicto, ErrorReglaNegocio

from .models import ColumnaTablero, Tarea
from .services import ESTADOS_TERMINALES_TAREA, asegurar_tablero, cambiar_estado_tarea

ESTADOS_OBLIGATORIOS = (EstadoTarea.PENDIENTE, EstadoTarea.EN_PROGRESO, EstadoTarea.COMPLETADA)
DESPLAZAMIENTO_ORDEN = 1000


# --- consulta --------------------------------------------------------------------------


def columnas_activas(tablero):
    return list(tablero.columnas.filter(activo=True).order_by("orden"))


def _primera_por_estado(columnas):
    primeras = {}
    for columna in columnas:
        primeras.setdefault(columna.estado, columna)
    return primeras


def columna_efectiva(tarea, columnas_por_id, primera_por_estado):
    """Columna donde se muestra `tarea`, o `None` si su estado no tiene columna."""
    columna = columnas_por_id.get(tarea.columna_id)
    if columna is not None and columna.estado == tarea.estado:
        return columna
    return primera_por_estado.get(tarea.estado)


def _tareas_hoja(proyecto):
    """Tareas activas del proyecto que no tienen subtareas activas."""
    return (
        Tarea.objects.filter(proyecto=proyecto, activo=True)
        .annotate(n_hijas=Count("subtareas", filter=Q(subtareas__activo=True)))
        .filter(n_hijas=0)
        .select_related("responsable", "tarea_padre", "sprint")
        .order_by("orden_tablero", "orden", "codigo")
    )


def _tarjeta(tarea, hoy):
    padre = tarea.tarea_padre
    return {
        "id": str(tarea.id),
        "codigo": tarea.codigo,
        "nombre": tarea.nombre,
        "tipo": tarea.tipo,
        "prioridad": tarea.prioridad,
        "estado": tarea.estado,
        "responsable": str(tarea.responsable_id) if tarea.responsable_id else None,
        "responsable_nombre": tarea.responsable.nombre if tarea.responsable_id else None,
        "fecha_fin_plan": tarea.fecha_fin_plan.isoformat(),
        "horas_estimadas": str(tarea.horas_estimadas),
        "horas_ejecutadas": str(tarea.horas_ejecutadas),
        "horas_restantes": (
            str(tarea.horas_restantes) if tarea.horas_restantes is not None else None
        ),
        "avance": str(tarea.avance),
        "epica_clave": tarea.epica_clave,
        "epica_nombre": tarea.epica_nombre,
        "sprint": str(tarea.sprint_id) if tarea.sprint_id else None,
        "padre": (
            {"id": str(padre.id), "codigo": padre.codigo, "nombre": padre.nombre} if padre else None
        ),
        "vencida": tarea.estado not in ESTADOS_TERMINALES_TAREA and tarea.fecha_fin_plan < hoy,
        "clave_jira": tarea.clave_jira,
        "bloqueada_por_jira": bool(tarea.clave_jira),
        "actualizado_en": tarea.actualizado_en.isoformat(),
    }


def _resumen_sprint(sprint):
    if sprint is None:
        return None
    return {
        "id": str(sprint.id),
        "nombre": sprint.nombre,
        "estado": sprint.estado,
        "fecha_inicio": sprint.fecha_inicio.isoformat() if sprint.fecha_inicio else None,
        "fecha_fin": sprint.fecha_fin.isoformat() if sprint.fecha_fin else None,
        "meta": sprint.meta,
    }


def configuracion(proyecto):
    """Configuración del tablero y sus columnas (sin tarjetas)."""
    tablero = asegurar_tablero(proyecto)
    sprint_activo = proyecto.sprints.filter(activo=True, estado=EstadoSprint.ACTIVO).first()
    return {
        "id": str(tablero.id),
        "proyecto": str(proyecto.id),
        "tipo": tablero.tipo,
        "duracion_sprint_dias": tablero.duracion_sprint_dias,
        "horas_por_jornada": str(tablero.horas_por_jornada),
        "sincronizado_jira": bool(proyecto.clave_jira),
        "sprint_activo": _resumen_sprint(sprint_activo),
        "columnas": [
            {
                "id": str(c.id),
                "nombre": c.nombre,
                "orden": c.orden,
                "estado": c.estado,
                "limite_wip": c.limite_wip,
            }
            for c in columnas_activas(tablero)
        ],
    }


def armar_tablero(proyecto, queryset_tareas, *, sprint=None, filtros=None):
    """Tarjetas del proyecto agrupadas por columna.

    `queryset_tareas` ya viene acotado al alcance del usuario. `sprint`: `"activo"` (por defecto
    en Scrum), `"backlog"`, `"todos"` o el id de un sprint. En Kanban se muestra todo salvo que se
    indique un sprint.
    """
    filtros = filtros or {}
    tablero = asegurar_tablero(proyecto)
    config = configuracion(proyecto)
    columnas = columnas_activas(tablero)
    por_id = {c.id: c for c in columnas}
    primeras = _primera_por_estado(columnas)
    hoy = datetime.date.today()

    if sprint is None:
        sprint = "activo" if tablero.tipo == TipoTablero.SCRUM else "todos"

    tareas = _tareas_hoja(proyecto).filter(pk__in=queryset_tareas.values("pk"))
    if sprint == "activo":
        tareas = tareas.filter(sprint__estado=EstadoSprint.ACTIVO, sprint__activo=True)
    elif sprint == "backlog":
        tareas = tareas.filter(sprint__isnull=True)
    elif sprint != "todos":
        tareas = tareas.filter(sprint_id=sprint)

    if filtros.get("responsable"):
        tareas = tareas.filter(responsable_id=filtros["responsable"])
    if filtros.get("epica"):
        tareas = tareas.filter(epica_clave=filtros["epica"])
    if filtros.get("tipo"):
        tareas = tareas.filter(tipo=filtros["tipo"])
    if filtros.get("q"):
        texto = filtros["q"]
        tareas = tareas.filter(Q(codigo__icontains=texto) | Q(nombre__icontains=texto))

    resultado = [
        {
            "id": str(c.id),
            "nombre": c.nombre,
            "orden": c.orden,
            "estado": c.estado,
            "limite_wip": c.limite_wip,
            "total": 0,
            "excede_wip": False,
            "tarjetas": [],
        }
        for c in columnas
    ]
    por_columna = {c["id"]: c for c in resultado}
    sin_columna = []
    for tarea in tareas:
        columna = columna_efectiva(tarea, por_id, primeras)
        tarjeta = _tarjeta(tarea, hoy)
        if columna is None:
            sin_columna.append(tarjeta)
        else:
            por_columna[str(columna.id)]["tarjetas"].append(tarjeta)
    for columna in resultado:
        columna["total"] = len(columna["tarjetas"])
        columna["excede_wip"] = bool(
            columna["limite_wip"] and columna["total"] > columna["limite_wip"]
        )

    return {
        "tablero": config,
        "sprint": sprint if sprint in ("activo", "backlog", "todos") else str(sprint),
        "columnas": resultado,
        "sin_columna": sin_columna,
    }


# --- mover tarjetas --------------------------------------------------------------------


def _ocupacion(proyecto, columna, columnas, excluir_pk):
    """Tarjetas del proyecto que hoy están en `columna` (para el límite WIP)."""
    por_id = {c.id: c for c in columnas}
    primeras = _primera_por_estado(columnas)
    return [
        t
        for t in _tareas_hoja(proyecto)
        if t.pk != excluir_pk
        and (efectiva := columna_efectiva(t, por_id, primeras)) is not None
        and efectiva.pk == columna.pk
    ]


@transaction.atomic
def mover_tarjeta(tarea, columna_id, usuario, *, posicion=None, actualizado_en=None, nota=None):
    """Mueve `tarea` a otra columna (y, si hace falta, cambia su estado) o a otra posición.

    Devuelve la tarjeta actualizada. Errores: 422 si es de Jira o la columna alcanzó su límite
    WIP; 409 si la tarjeta cambió desde que el cliente la leyó.
    """
    tarea = Tarea.objects.select_for_update().select_related("proyecto").get(pk=tarea.pk)
    if tarea.clave_jira:
        raise ErrorReglaNegocio(
            "Esta tarea viene de Jira y se mueve en Jira: aquí no se puede cambiar su estado."
        )
    if actualizado_en:
        enviado = parse_datetime(str(actualizado_en))
        if enviado is None:
            raise ValidationError({"actualizado_en": ["Fecha y hora inválidas."]})
        if enviado != tarea.actualizado_en:
            raise ErrorConflicto(
                "La tarjeta cambió mientras la movía. Recargue el tablero e inténtelo de nuevo."
            )

    tablero = asegurar_tablero(tarea.proyecto)
    columnas = columnas_activas(tablero)
    destino = next((c for c in columnas if str(c.id) == str(columna_id)), None)
    if destino is None:
        raise ValidationError({"columna": ["La columna no existe en el tablero de este proyecto."]})

    por_id = {c.id: c for c in columnas}
    actual = columna_efectiva(tarea, por_id, _primera_por_estado(columnas))
    cambia_columna = actual is None or actual.pk != destino.pk

    if cambia_columna and destino.limite_wip:
        ocupadas = _ocupacion(tarea.proyecto, destino, columnas, tarea.pk)
        if len(ocupadas) >= destino.limite_wip:
            raise ErrorReglaNegocio(
                f"La columna «{destino.nombre}» alcanzó su límite de {destino.limite_wip} "
                "tarea(s) en curso."
            )

    if tarea.estado != destino.estado:
        cambiar_estado_tarea(tarea, destino.estado, usuario, nota=nota)
        tarea.refresh_from_db()

    tarea.columna = destino
    tarea.save(update_fields=["columna", "actualizado_en"])

    if posicion is not None:
        _colocar_en_posicion(tarea, destino, columnas, int(posicion))
    tarea.refresh_from_db()
    return _tarjeta(
        Tarea.objects.select_related("responsable", "tarea_padre", "sprint").get(pk=tarea.pk),
        datetime.date.today(),
    )


def _colocar_en_posicion(tarea, destino, columnas, posicion):
    """Renumera `orden_tablero` de la columna dejando `tarea` en `posicion` (base 0)."""
    por_id = {c.id: c for c in columnas}
    primeras = _primera_por_estado(columnas)
    hermanas = [
        t
        for t in _tareas_hoja(tarea.proyecto)
        if t.pk != tarea.pk
        and (efectiva := columna_efectiva(t, por_id, primeras)) is not None
        and efectiva.pk == destino.pk
    ]
    posicion = max(0, min(posicion, len(hermanas)))
    hermanas.insert(posicion, tarea)
    for indice, t in enumerate(hermanas):
        if t.orden_tablero != indice:
            Tarea.objects.filter(pk=t.pk).update(orden_tablero=indice)


# --- configuración de columnas ---------------------------------------------------------


@transaction.atomic
def configurar_tablero(proyecto, usuario, *, tipo=None, duracion_sprint_dias=None,
                       horas_por_jornada=None, columnas=None):
    """Cambia el tipo, la duración del sprint, la jornada y/o reemplaza las columnas.

    `columnas` es la lista completa en el orden deseado: cada elemento lleva `id` (existente) o
    no (nueva), `nombre`, `estado` y `limite_wip`. Las que falten se desactivan y sus tareas
    vuelven a mostrarse según su estado.
    """
    tablero = asegurar_tablero(proyecto)

    if tipo is not None:
        tablero.tipo = tipo
    if duracion_sprint_dias is not None:
        tablero.duracion_sprint_dias = duracion_sprint_dias
    if horas_por_jornada is not None:
        tablero.horas_por_jornada = horas_por_jornada
    tablero.actualizado_por = usuario
    tablero.save()

    if columnas is not None:
        _reemplazar_columnas(tablero, columnas, usuario)
    return configuracion(proyecto)


def _validar_columnas(columnas):
    if not columnas:
        raise ValidationError({"columnas": ["El tablero necesita al menos una columna."]})
    nombres = [c["nombre"].strip().lower() for c in columnas]
    if len(set(nombres)) != len(nombres):
        raise ValidationError({"columnas": ["Los nombres de las columnas no pueden repetirse."]})
    estados = {c["estado"] for c in columnas}
    faltan = [e for e in ESTADOS_OBLIGATORIOS if e not in estados]
    if faltan:
        etiquetas = ", ".join(EstadoTarea(e).label for e in faltan)
        raise ValidationError(
            {"columnas": [f"Debe haber al menos una columna para: {etiquetas}."]}
        )


def _reemplazar_columnas(tablero, entrada, usuario):
    _validar_columnas(entrada)
    existentes = {str(c.id): c for c in tablero.columnas.filter(activo=True)}
    ids_entrada = {str(c["id"]) for c in entrada if c.get("id")}
    desconocidas = ids_entrada - set(existentes)
    if desconocidas:
        raise ValidationError({"columnas": ["Hay columnas que no pertenecen a este tablero."]})

    # Se liberan los órdenes antes de asignar los nuevos: la restricción única es inmediata.
    tablero.columnas.filter(activo=True).update(orden=_desplazado())

    for columna_id, columna in existentes.items():
        if columna_id not in ids_entrada:
            columna.activo = False
            columna.actualizado_por = usuario
            columna.save(update_fields=["activo", "actualizado_por", "actualizado_en"])
            Tarea.objects.filter(columna=columna).update(columna=None)

    for orden, datos in enumerate(entrada, start=1):
        columna = existentes.get(str(datos.get("id"))) if datos.get("id") else None
        if columna is None:
            columna = ColumnaTablero(tablero=tablero, creado_por=usuario)
        elif columna.estado != datos["estado"]:
            # Una tarjeta ubicada en esta columna ya no coincide con su estado: se recalcula.
            Tarea.objects.filter(columna=columna).update(columna=None)
        columna.nombre = datos["nombre"].strip()
        columna.estado = datos["estado"]
        columna.limite_wip = datos.get("limite_wip") or None
        columna.orden = orden
        columna.actualizado_por = usuario
        columna.save()


def _desplazado():
    from django.db.models import F

    return F("orden") + DESPLAZAMIENTO_ORDEN

