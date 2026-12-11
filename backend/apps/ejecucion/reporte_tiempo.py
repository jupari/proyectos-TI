"""Tiempo trabajado por día de un proyecto: cuántas horas dedicó cada recurso y en qué
actividades (pestaña «Métricas» del tablero, fase 17).

Reúne las tres fuentes de horas del sistema sin contarlas dos veces:

* `RegistroTrabajo`: el detalle del tablero (tarjetas y cronómetro). Su consolidado diario
  (`RegistroEjecucion` con origen TABLERO) se omite a propósito, porque es la misma hora.
* `RegistroEjecucion` de origen JIRA (worklogs importados de Tempo) y MANUAL (horas cargadas a
  mano en «Mi registro de horas»). Los diarios se ubican en su día; los semanales o mensuales no
  se pueden repartir por día y salen aparte, en `periodos`.
"""

import datetime
from decimal import Decimal

from django.db.models import Q
from rest_framework.exceptions import ValidationError

from apps.core.choices import OrigenRegistro, Periodicidad

from .models import RegistroEjecucion, RegistroTrabajo

MAX_DIAS = 366
DIAS_POR_DEFECTO = 14

ETIQUETA_ORIGEN = {
    "TABLERO": "Tablero",
    "CRONOMETRO": "Cronómetro",
    OrigenRegistro.JIRA: "Jira/Tempo",
    OrigenRegistro.MANUAL: "Manual",
}


def _horas(valor) -> float:
    return float((valor or Decimal(0)).quantize(Decimal("0.01")))


def interpretar_rango(desde, hasta, hoy: datetime.date):
    """`desde`/`hasta` llegan como texto ISO (o vacíos): sin ellos, los últimos 14 días."""

    def fecha(valor, nombre):
        if not valor:
            return None
        try:
            return datetime.date.fromisoformat(str(valor))
        except ValueError:
            raise ValidationError({nombre: ["Use el formato AAAA-MM-DD."]}) from None

    fin = fecha(hasta, "hasta") or hoy
    inicio = fecha(desde, "desde") or fin - datetime.timedelta(days=DIAS_POR_DEFECTO - 1)
    if inicio > fin:
        raise ValidationError({"desde": ["La fecha inicial no puede ser posterior a la final."]})
    if (fin - inicio).days + 1 > MAX_DIAS:
        raise ValidationError({"desde": [f"El rango no puede superar {MAX_DIAS} días."]})
    return inicio, fin


def _actividad(*, tarea, horas, comentario, origen, estado, hora_inicio=None):
    return {
        "tarea_id": str(tarea.id) if tarea else None,
        "tarea_codigo": tarea.codigo if tarea else "",
        "tarea_nombre": tarea.nombre if tarea else "Sin tarea asociada",
        "horas": _horas(horas),
        "comentario": (comentario or "").strip(),
        "origen": origen,
        "origen_etiqueta": ETIQUETA_ORIGEN.get(origen, origen),
        "estado_aprobacion": estado,
        "hora_inicio": hora_inicio.strftime("%H:%M") if hora_inicio else None,
    }


def _consultas(proyecto, desde, hasta):
    trabajos = RegistroTrabajo.objects.filter(
        activo=True, tarea__proyecto=proyecto, fecha__gte=desde, fecha__lte=hasta
    ).select_related("tarea", "recurso", "registro")
    ejecuciones = (
        RegistroEjecucion.objects.filter(
            activo=True, proyecto=proyecto, origen__in=[OrigenRegistro.JIRA, OrigenRegistro.MANUAL]
        )
        .filter(
            Q(
                periodicidad=Periodicidad.DIARIA,
                periodo_inicio__gte=desde,
                periodo_inicio__lte=hasta,
            )
            | (
                ~Q(periodicidad=Periodicidad.DIARIA)
                & Q(periodo_inicio__lte=hasta, periodo_fin__gte=desde)
            )
        )
        .select_related("tarea", "recurso")
    )
    return trabajos, ejecuciones


def recursos_del_rango(proyecto, desde, hasta):
    """Quiénes registraron horas en el rango (sin filtrar por persona): alimenta el filtro."""
    trabajos, ejecuciones = _consultas(proyecto, desde, hasta)
    personas = {t.recurso_id: t.recurso.nombre for t in trabajos}
    personas.update({e.recurso_id: e.recurso.nombre for e in ejecuciones})
    return sorted(
        ({"id": str(i), "nombre": n} for i, n in personas.items()), key=lambda r: r["nombre"]
    )


def reporte(proyecto, desde, hasta, *, recurso_id=None):
    """Horas por día y recurso con sus actividades. `recurso_id` acota a una sola persona."""
    trabajos, ejecuciones = _consultas(proyecto, desde, hasta)
    if recurso_id:
        trabajos = trabajos.filter(recurso_id=recurso_id)
        ejecuciones = ejecuciones.filter(recurso_id=recurso_id)

    dias: dict[datetime.date, dict] = {}
    totales: dict = {}
    periodos = []

    def anotar(fecha, recurso, actividad):
        dia = dias.setdefault(fecha, {})
        persona = dia.setdefault(
            recurso.id,
            {"recurso_id": str(recurso.id), "recurso_nombre": recurso.nombre, "actividades": []},
        )
        persona["actividades"].append(actividad)
        resumen = totales.setdefault(
            recurso.id,
            {"recurso_id": str(recurso.id), "recurso_nombre": recurso.nombre, "fechas": set()},
        )
        resumen.setdefault("horas", 0.0)
        resumen["horas"] += actividad["horas"]
        resumen["fechas"].add(fecha)

    for trabajo in trabajos:
        estado = trabajo.registro.estado_aprobacion if trabajo.registro else None
        anotar(
            trabajo.fecha,
            trabajo.recurso,
            _actividad(
                tarea=trabajo.tarea,
                horas=trabajo.horas,
                comentario=trabajo.comentario,
                origen=trabajo.origen,
                estado=estado,
                hora_inicio=trabajo.hora_inicio,
            ),
        )

    for registro in ejecuciones:
        actividad = _actividad(
            tarea=registro.tarea,
            horas=registro.horas,
            comentario=registro.descripcion,
            origen=registro.origen,
            estado=registro.estado_aprobacion,
        )
        if registro.periodicidad == Periodicidad.DIARIA:
            anotar(registro.periodo_inicio, registro.recurso, actividad)
        else:
            periodos.append(
                {
                    "recurso_id": str(registro.recurso.id),
                    "recurso_nombre": registro.recurso.nombre,
                    "periodicidad": registro.periodicidad,
                    "periodo_inicio": registro.periodo_inicio.isoformat(),
                    "periodo_fin": registro.periodo_fin.isoformat(),
                    **actividad,
                }
            )

    salida_dias = []
    for fecha in sorted(dias, reverse=True):
        personas = sorted(dias[fecha].values(), key=lambda p: p["recurso_nombre"])
        for persona in personas:
            persona["horas"] = round(sum(a["horas"] for a in persona["actividades"]), 2)
            persona["actividades"].sort(key=lambda a: (-a["horas"], a["tarea_codigo"]))
        salida_dias.append(
            {
                "fecha": fecha.isoformat(),
                "horas": round(sum(p["horas"] for p in personas), 2),
                "recursos": personas,
            }
        )

    por_recurso = sorted(
        (
            {
                "recurso_id": r["recurso_id"],
                "recurso_nombre": r["recurso_nombre"],
                "horas": round(r["horas"], 2),
                "dias": len(r["fechas"]),
            }
            for r in totales.values()
        ),
        key=lambda r: (-r["horas"], r["recurso_nombre"]),
    )
    periodos.sort(key=lambda p: (p["periodo_inicio"], p["recurso_nombre"]))
    return {
        "desde": desde.isoformat(),
        "hasta": hasta.isoformat(),
        "total_horas": round(sum(d["horas"] for d in salida_dias), 2),
        "dias_con_horas": len(salida_dias),
        "dias": salida_dias,
        "por_recurso": por_recurso,
        "periodos": periodos,
    }
