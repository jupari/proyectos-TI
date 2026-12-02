"""Historia de horas de un producto (docs/plan/fase-16-hoja-de-vida-producto.md, fase 2).

No guarda nada: es una vista calculada sobre las horas **aprobadas** de todos los proyectos que
construyeron y mantienen el producto. Lo que se registra desde la puesta en producción
(`Producto.fecha_produccion`) se cuenta aparte, como mantenimiento y soporte."""

import datetime
from collections import defaultdict
from decimal import Decimal

from apps.core.calculos import division_segura, meses_entre
from apps.core.choices import EstadoAprobacion

CERO = Decimal("0")


def _redondear(valor):
    return float(Decimal(valor).quantize(Decimal("0.01")))


def _costo(valor, con_costos):
    return _redondear(valor) if con_costos else None


def historia_horas(producto, con_costos=False):
    """Horas aprobadas del producto por mes, proyecto, persona y perfil.

    `con_costos` decide si se incluyen los valores en dinero (solo quien tiene permiso)."""
    from apps.ejecucion.models import RegistroEjecucion
    from apps.recursos.models import AsignacionRecurso

    proyectos = list(producto.proyectos.filter(activo=True).order_by("codigo"))
    ids = [p.id for p in proyectos]
    corte = producto.fecha_produccion

    planeadas = defaultdict(lambda: CERO)
    for asignacion in AsignacionRecurso.objects.filter(activo=True, proyecto_id__in=ids):
        planeadas[asignacion.proyecto_id] += asignacion.horas_planeadas

    registros = RegistroEjecucion.objects.filter(
        activo=True, estado_aprobacion=EstadoAprobacion.APROBADO, proyecto_id__in=ids
    ).select_related("recurso", "recurso__perfil")

    por_mes = defaultdict(lambda: [CERO, CERO])  # [construcción, posproducción]
    por_proyecto = defaultdict(lambda: [CERO, CERO])  # [horas, costo]
    por_recurso = {}
    por_perfil = defaultdict(lambda: [CERO, CERO])
    construccion = posproduccion = costo_construccion = costo_total = CERO

    for registro in registros:
        horas, costo = registro.horas, registro.costo
        despues = bool(corte) and registro.periodo_inicio >= corte
        por_mes[(registro.periodo_inicio.year, registro.periodo_inicio.month)][
            1 if despues else 0
        ] += horas
        if despues:
            posproduccion += horas
        else:
            construccion += horas
            costo_construccion += costo
        costo_total += costo

        acumulado = por_proyecto[registro.proyecto_id]
        acumulado[0] += horas
        acumulado[1] += costo

        recurso = registro.recurso
        persona = por_recurso.setdefault(
            recurso.id,
            {
                "id": str(recurso.id),
                "nombre": recurso.nombre,
                "perfil": recurso.perfil.nombre if recurso.perfil else "Sin perfil",
                "horas": CERO,
                "costo": CERO,
            },
        )
        persona["horas"] += horas
        persona["costo"] += costo
        perfil = por_perfil[persona["perfil"]]
        perfil[0] += horas
        perfil[1] += costo

    meses = []
    if por_mes:
        primero, ultimo = min(por_mes), max(por_mes)
        for anio, mes in meses_entre(
            datetime.date(primero[0], primero[1], 1), datetime.date(ultimo[0], ultimo[1], 1)
        ):
            c, p = por_mes.get((anio, mes), [CERO, CERO])
            meses.append(
                {
                    "mes": f"{anio}-{mes:02d}",
                    "construccion": _redondear(c),
                    "posproduccion": _redondear(p),
                    "total": _redondear(c + p),
                }
            )

    horas_planeadas = sum(planeadas.values(), CERO)
    horas_ejecutadas = construccion + posproduccion
    pct = division_segura(horas_ejecutadas, horas_planeadas)

    return {
        "producto": {
            "id": str(producto.id),
            "codigo": producto.codigo,
            "nombre": producto.nombre,
            "fecha_produccion": corte.isoformat() if corte else None,
        },
        "puede_ver_costos": con_costos,
        "resumen": {
            "horas_planeadas": _redondear(horas_planeadas),
            "horas_ejecutadas": _redondear(horas_ejecutadas),
            "horas_construccion": _redondear(construccion),
            "horas_posproduccion": _redondear(posproduccion),
            "pct_horas": _redondear(pct * 100) if pct is not None else None,
            "costo_ejecutado": _costo(costo_total, con_costos),
            "costo_construccion": _costo(costo_construccion, con_costos),
            "primer_mes": meses[0]["mes"] if meses else None,
            "ultimo_mes": meses[-1]["mes"] if meses else None,
        },
        "por_mes": meses,
        "por_proyecto": [
            {
                "id": str(p.id),
                "codigo": p.codigo,
                "nombre": p.nombre,
                "estado": p.estado,
                "horas_planeadas": _redondear(planeadas[p.id]),
                "horas_ejecutadas": _redondear(por_proyecto[p.id][0]),
                "pct_horas": (
                    _redondear(division_segura(por_proyecto[p.id][0], planeadas[p.id]) * 100)
                    if planeadas[p.id]
                    else None
                ),
                "costo": _costo(por_proyecto[p.id][1], con_costos),
            }
            for p in proyectos
        ],
        "por_recurso": [
            {
                "id": p["id"],
                "nombre": p["nombre"],
                "perfil": p["perfil"],
                "horas": _redondear(p["horas"]),
                "costo": _costo(p["costo"], con_costos),
            }
            for p in sorted(por_recurso.values(), key=lambda p: -p["horas"])
        ],
        "por_perfil": [
            {"perfil": nombre, "horas": _redondear(h), "costo": _costo(c, con_costos)}
            for nombre, (h, c) in sorted(por_perfil.items(), key=lambda par: -par[1][0])
        ],
    }
