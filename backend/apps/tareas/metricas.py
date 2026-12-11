"""Métricas del tablero (docs/plan/fase-17, fase 9): burndown, velocidad, flujo acumulado y
tiempo de ciclo.

No hay una foto diaria del tablero: todo se reconstruye con lo que ya se guarda, que son las
fechas de las tareas, el tiempo registrado y la bitácora de cambios de estado. Por eso:

* Las tareas que cambian de estado fuera de la aplicación (la importación de Jira) no dejan
  rastro en la bitácora: se toman con su estado actual desde el día en que se crearon aquí.
* Como en el tablero, una tarjeta es una tarea sin subtareas.
"""

import datetime
import statistics

from django.db.models import Sum
from django.utils import timezone

from apps.core.choices import EstadoSprint, EstadoTarea, TipoEvento
from apps.expediente.models import EntradaBitacora

from .models import Sprint
from .tablero import _tareas_hoja

ESTADOS = [e.value for e in EstadoTarea]
ESTADOS_ABIERTOS = [
    EstadoTarea.PENDIENTE,
    EstadoTarea.EN_PROGRESO,
    EstadoTarea.EN_REVISION,
    EstadoTarea.BLOQUEADA,
]
SPRINTS_EN_VELOCIDAD = 6
MIN_DIAS, MAX_DIAS = 7, 180


def _horas(valor) -> float:
    return float(valor or 0)


def _dia(momento: datetime.datetime) -> datetime.date:
    return timezone.localtime(momento).date() if timezone.is_aware(momento) else momento.date()


def _hoy() -> datetime.date:
    return timezone.localdate()


def acotar_dias(valor, defecto: int) -> int:
    try:
        dias = int(valor)
    except (TypeError, ValueError):
        return defecto
    return max(MIN_DIAS, min(MAX_DIAS, dias))


def _habiles(desde: datetime.date, hasta: datetime.date) -> int:
    """Días de lunes a viernes entre dos fechas, ambas incluidas."""
    total, dia = 0, desde
    while dia <= hasta:
        if dia.weekday() < 5:
            total += 1
        dia += datetime.timedelta(days=1)
    return total


# ---------------------------------------------------------------- burndown


def fecha_de_cierre_de_tarea(tarea) -> datetime.date | None:
    """Día en que se completó: la fecha de fin real o, si falta, el último cambio."""
    if tarea.estado != EstadoTarea.COMPLETADA:
        return None
    return tarea.fecha_fin_real or _dia(tarea.actualizado_en)


def burndown(sprint: Sprint, tareas_visibles, hoy: datetime.date | None = None) -> dict:
    """Horas que faltan por día frente a la línea ideal.

    Parte de las horas comprometidas al iniciar (o de la suma actual si el sprint aún no se
    inició) y resta las horas estimadas de cada tarea el día que se completa.
    """
    hoy = hoy or _hoy()
    tareas = list(
        _tareas_hoja(sprint.proyecto).filter(sprint=sprint, pk__in=tareas_visibles.values("pk"))
    )
    alcance = sum(_horas(t.horas_estimadas) for t in tareas)
    base = _horas(sprint.horas_comprometidas) or alcance
    cierres = [(fecha_de_cierre_de_tarea(t), _horas(t.horas_estimadas)) for t in tareas]
    resultado = {
        "sprint": {
            "id": str(sprint.id),
            "nombre": sprint.nombre,
            "estado": sprint.estado,
            "fecha_inicio": sprint.fecha_inicio.isoformat() if sprint.fecha_inicio else None,
            "fecha_fin": sprint.fecha_fin.isoformat() if sprint.fecha_fin else None,
        },
        "horas_comprometidas": round(base, 2),
        "alcance_actual": round(alcance, 2),
        "horas_completadas": round(sum(h for f, h in cierres if f), 2),
        "tareas": len(tareas),
        "tareas_completadas": sum(1 for f, _ in cierres if f),
        "dias": [],
    }
    if not sprint.fecha_inicio or not sprint.fecha_fin or sprint.fecha_fin < sprint.fecha_inicio:
        return resultado

    total_habiles = max(_habiles(sprint.fecha_inicio, sprint.fecha_fin), 1)
    dia = sprint.fecha_inicio
    while dia <= sprint.fecha_fin:
        hecho = sum(h for f, h in cierres if f and f <= dia)
        ideal = base * (1 - _habiles(sprint.fecha_inicio, dia) / total_habiles)
        resultado["dias"].append(
            {
                "fecha": dia.isoformat(),
                "ideal": round(max(ideal, 0), 2),
                "restantes": None if dia > hoy else round(max(base - hecho, 0), 2),
            }
        )
        dia += datetime.timedelta(days=1)
    return resultado


# ---------------------------------------------------------------- velocidad


def velocidad(proyecto, tareas_visibles) -> dict:
    """Horas completadas por sprint: los últimos cerrados y, aparte, el que está en curso."""
    base = _tareas_hoja(proyecto).filter(pk__in=tareas_visibles.values("pk"))

    def fila(sprint):
        tareas = base.filter(sprint=sprint)
        completadas = tareas.filter(estado=EstadoTarea.COMPLETADA)
        return {
            "id": str(sprint.id),
            "nombre": sprint.nombre,
            "estado": sprint.estado,
            "fecha_fin": (sprint.fecha_cierre or sprint.fecha_fin or datetime.date.min).isoformat()
            if (sprint.fecha_cierre or sprint.fecha_fin)
            else None,
            "comprometidas": round(_horas(sprint.horas_comprometidas), 2),
            "completadas": round(_horas(completadas.aggregate(t=Sum("horas_estimadas"))["t"]), 2),
            "tareas": tareas.count(),
            "tareas_completadas": completadas.count(),
        }

    cerrados = list(
        Sprint.objects.filter(proyecto=proyecto, activo=True, estado=EstadoSprint.CERRADO).order_by(
            "-fecha_cierre", "-fecha_fin", "-creado_en"
        )[:SPRINTS_EN_VELOCIDAD]
    )
    cerrados.reverse()  # del más antiguo al más reciente, como se lee un gráfico
    filas = [fila(s) for s in cerrados]
    en_curso = Sprint.objects.filter(
        proyecto=proyecto, activo=True, estado=EstadoSprint.ACTIVO
    ).first()
    promedio = round(sum(f["completadas"] for f in filas) / len(filas), 2) if filas else None
    return {
        "sprints": filas,
        "en_curso": fila(en_curso) if en_curso else None,
        "promedio": promedio,
    }


# ------------------------------------------------- cronología de estados


def _cronologias(tareas) -> dict:
    """Para cada tarea, la lista `[(día, estado)]` en orden: su estado inicial y cada cambio."""
    ids = [t.id for t in tareas]
    eventos: dict = {}
    consulta = EntradaBitacora.objects.filter(
        entidad="Tarea", tipo_evento=TipoEvento.CAMBIO_ESTADO, entidad_id__in=ids
    ).order_by("ocurrido_en")
    for e in consulta.values_list("entidad_id", "ocurrido_en", "datos_antes", "datos_despues"):
        eventos.setdefault(e[0], []).append(e[1:])

    resultado = {}
    for t in tareas:
        propios = eventos.get(t.id, [])
        inicial = (propios[0][1] or {}).get("estado") if propios else None
        puntos = [(_dia(t.creado_en), inicial or t.estado)]
        for momento, _antes, despues in propios:
            estado = (despues or {}).get("estado")
            if estado:
                puntos.append((_dia(momento), estado))
        resultado[t.id] = {"puntos": puntos, "con_eventos": bool(propios)}
    return resultado


def _estado_en(puntos, dia):
    estado = None
    for fecha, valor in puntos:
        if fecha > dia:
            break
        estado = valor
    return estado


# ----------------------------------------------------------- flujo acumulado


def flujo_acumulado(proyecto, tareas_visibles, dias: int, hoy: datetime.date | None = None) -> dict:
    """Cuántas tareas hay en cada estado al final de cada uno de los últimos `dias` días."""
    hoy = hoy or _hoy()
    tareas = list(_tareas_hoja(proyecto).filter(pk__in=tareas_visibles.values("pk")))
    cronologias = _cronologias(tareas)

    serie = []
    for corrimiento in range(dias - 1, -1, -1):
        dia = hoy - datetime.timedelta(days=corrimiento)
        conteos = dict.fromkeys(ESTADOS, 0)
        for t in tareas:
            estado = _estado_en(cronologias[t.id]["puntos"], dia)
            if estado in conteos:
                conteos[estado] += 1
        serie.append({"fecha": dia.isoformat(), "conteos": conteos})
    return {
        "estados": ESTADOS,
        "dias": serie,
        "tareas": len(tareas),
        "sin_historial": sum(1 for t in tareas if not cronologias[t.id]["con_eventos"]),
    }


# -------------------------------------------------------------- tiempo de ciclo


def tiempo_ciclo(proyecto, tareas_visibles, dias: int, hoy: datetime.date | None = None) -> dict:
    """Días que tardan las tareas en llegar de «En progreso» a «Completada», y cuánto pasan en
    cada estado. Solo cuenta las completadas dentro de la ventana de `dias`."""
    hoy = hoy or _hoy()
    desde = hoy - datetime.timedelta(days=dias)
    tareas = [
        t
        for t in _tareas_hoja(proyecto)
        .filter(pk__in=tareas_visibles.values("pk"), estado=EstadoTarea.COMPLETADA)
        .select_related("responsable")
    ]
    tareas = [t for t in tareas if (c := fecha_de_cierre_de_tarea(t)) and desde <= c <= hoy]
    cronologias = _cronologias(tareas)

    ciclos, sin_dato = [], 0
    por_estado: dict[str, list[int]] = {}
    for t in tareas:
        cierre = fecha_de_cierre_de_tarea(t)
        puntos = cronologias[t.id]["puntos"]
        inicio = next((f for f, e in puntos if e == EstadoTarea.EN_PROGRESO), None)
        inicio = inicio or t.fecha_inicio_real
        if inicio is None:
            sin_dato += 1
        else:
            ciclos.append(
                {
                    "id": str(t.id),
                    "codigo": t.codigo,
                    "nombre": t.nombre,
                    "responsable": t.responsable.nombre if t.responsable_id else None,
                    "fecha_fin": cierre.isoformat(),
                    "dias": max((cierre - inicio).days, 0),
                }
            )
        if cronologias[t.id]["con_eventos"]:
            segmentos: dict[str, int] = {}
            for i, (fecha, estado) in enumerate(puntos):
                siguiente = puntos[i + 1][0] if i + 1 < len(puntos) else cierre
                segmentos[estado] = segmentos.get(estado, 0) + max((siguiente - fecha).days, 0)
            for estado, total in segmentos.items():
                if estado in ESTADOS_ABIERTOS:
                    por_estado.setdefault(estado, []).append(total)

    valores = [c["dias"] for c in ciclos]
    ciclos.sort(key=lambda c: c["fecha_fin"], reverse=True)
    return {
        "dias_ventana": dias,
        "tareas": len(tareas),
        "con_ciclo": len(ciclos),
        "sin_dato": sin_dato,
        "promedio": round(sum(valores) / len(valores), 1) if valores else None,
        "mediana": round(float(statistics.median(valores)), 1) if valores else None,
        "maximo": max(valores) if valores else None,
        "recientes": ciclos[:20],
        "tiempo_en_estado": [
            {"estado": e, "promedio_dias": round(sum(por_estado[e]) / len(por_estado[e]), 1)}
            for e in ESTADOS_ABIERTOS
            if e in por_estado
        ],
    }
