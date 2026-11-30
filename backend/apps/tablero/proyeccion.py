"""Proyección semanal de los proyectos y sus recursos: cuántas horas tiene cada persona
en cada proyecto semana a semana, a partir de una fecha de inicio.

Dos lecturas sobre las mismas filas:
- `planeado`: las horas de las asignaciones, repartidas por días calendario entre sus
  fechas (la misma convención de prorrateo que usa el resto de la aplicación).
- `ejecutado`: las horas aprobadas, en la semana en que empieza su periodo."""

import datetime
from decimal import Decimal

from apps.core.calculos import prorratear_por_rango
from apps.core.choices import EstadoAprobacion

CERO = Decimal("0")
MAX_SEMANAS = 52
VISTAS = ("planeado", "ejecutado")


def semanas_desde(desde, cantidad):
    """`cantidad` bloques de 7 días que empiezan exactamente en `desde`."""
    return [
        (
            desde + datetime.timedelta(days=7 * i),
            desde + datetime.timedelta(days=7 * i + 6),
        )
        for i in range(cantidad)
    ]


def _indice_semana(semanas, fecha):
    for indice, (inicio, fin) in enumerate(semanas):
        if inicio <= fecha <= fin:
            return indice
    return None


def _redondear(valor):
    return float(Decimal(valor).quantize(Decimal("0.01")))


def _horas_planeadas(proyectos, semanas):
    from apps.recursos.models import AsignacionRecurso

    asignaciones = AsignacionRecurso.objects.filter(
        activo=True,
        proyecto__in=proyectos,
        fecha_desde__lte=semanas[-1][1],
        fecha_hasta__gte=semanas[0][0],
    ).select_related("recurso")
    filas = {}
    for asignacion in asignaciones:
        clave = (asignacion.proyecto_id, asignacion.recurso_id)
        fila = filas.setdefault(
            clave,
            {
                "recurso_nombre": asignacion.recurso.nombre,
                "roles": [],
                "horas": [CERO] * len(semanas),
            },
        )
        if asignacion.rol_en_proyecto and asignacion.rol_en_proyecto not in fila["roles"]:
            fila["roles"].append(asignacion.rol_en_proyecto)
        for indice, (inicio, fin) in enumerate(semanas):
            fila["horas"][indice] += prorratear_por_rango(
                asignacion.fecha_desde,
                asignacion.fecha_hasta,
                asignacion.horas_planeadas,
                inicio,
                fin,
            )
    return filas


def _horas_ejecutadas(proyectos, semanas):
    from apps.ejecucion.models import RegistroEjecucion

    registros = RegistroEjecucion.objects.filter(
        activo=True,
        estado_aprobacion=EstadoAprobacion.APROBADO,
        proyecto__in=proyectos,
        periodo_inicio__gte=semanas[0][0],
        periodo_inicio__lte=semanas[-1][1],
    ).select_related("recurso")
    filas = {}
    for registro in registros:
        indice = _indice_semana(semanas, registro.periodo_inicio)
        if indice is None:
            continue
        fila = filas.setdefault(
            (registro.proyecto_id, registro.recurso_id),
            {
                "recurso_nombre": registro.recurso.nombre,
                "roles": [],
                "horas": [CERO] * len(semanas),
            },
        )
        fila["horas"][indice] += registro.horas
    return filas


def proyeccion_recursos(proyectos, desde, cantidad_semanas, ver="planeado"):
    """Filas por proyecto y, dentro de cada uno, por recurso, con las horas de cada
    semana y los totales (por fila, por proyecto y general)."""
    semanas = semanas_desde(desde, cantidad_semanas)
    filas = (
        _horas_ejecutadas(proyectos, semanas)
        if ver == "ejecutado"
        else _horas_planeadas(proyectos, semanas)
    )

    por_proyecto = {}
    for (proyecto_id, recurso_id), fila in filas.items():
        por_proyecto.setdefault(proyecto_id, []).append((recurso_id, fila))

    resultado = []
    for proyecto in proyectos.filter(id__in=por_proyecto).order_by("codigo"):
        recursos = []
        horas_proyecto = [CERO] * len(semanas)
        for recurso_id, fila in sorted(
            por_proyecto[proyecto.id], key=lambda par: par[1]["recurso_nombre"]
        ):
            for indice, horas in enumerate(fila["horas"]):
                horas_proyecto[indice] += horas
            recursos.append(
                {
                    "id": str(recurso_id),
                    "nombre": fila["recurso_nombre"],
                    "rol": ", ".join(fila["roles"]),
                    "horas": [_redondear(h) for h in fila["horas"]],
                    "total": _redondear(sum(fila["horas"], CERO)),
                }
            )
        resultado.append(
            {
                "id": str(proyecto.id),
                "codigo": proyecto.codigo,
                "nombre": proyecto.nombre,
                "estado": proyecto.estado,
                "recursos": recursos,
                "horas": [_redondear(h) for h in horas_proyecto],
                "total": _redondear(sum(horas_proyecto, CERO)),
            }
        )

    totales = [
        _redondear(sum((Decimal(str(p["horas"][i])) for p in resultado), CERO))
        for i in range(len(semanas))
    ]
    total_general = _redondear(sum((Decimal(str(t)) for t in totales), CERO))
    return {
        "ver": ver,
        "desde": desde.isoformat(),
        "semanas": [{"inicio": i.isoformat(), "fin": f.isoformat()} for i, f in semanas],
        "proyectos": resultado,
        "totales": {"horas": totales, "total": total_general},
    }
