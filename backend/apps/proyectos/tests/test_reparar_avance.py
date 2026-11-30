import datetime
import importlib
from decimal import Decimal

import pytest
from django.apps import apps

from apps.core.choices import EstadoSeguimiento
from apps.proyectos.models import Proyecto
from apps.proyectos.tests.factories import ProyectoFactory
from apps.seguimiento.tests.factories import SeguimientoFactory

pytestmark = pytest.mark.django_db

reparar_avance = importlib.import_module(
    "apps.proyectos.migrations.0008_reparar_avance_reportado"
).reparar_avance


def _publicado(proyecto, avance, mes):
    return SeguimientoFactory(
        proyecto=proyecto,
        periodo_inicio=datetime.date(2026, mes, 1),
        periodo_fin=datetime.date(2026, mes, 28),
        fecha_corte=datetime.date(2026, mes, 28),
        avance_reportado=avance,
        estado=EstadoSeguimiento.PUBLICADO,
    )


def _avance(proyecto):
    return Proyecto.objects.get(pk=proyecto.pk).avance_reportado


def test_devuelve_el_avance_del_ultimo_seguimiento_publicado():
    proyecto = ProyectoFactory(avance_reportado=0)
    _publicado(proyecto, 40, 1)
    _publicado(proyecto, 70, 2)

    reparar_avance(apps, None)

    assert _avance(proyecto) == Decimal("70")


def test_ignora_borradores_y_proyectos_con_avance_desde_tareas():
    sin_publicar = ProyectoFactory(avance_reportado=15)
    SeguimientoFactory(proyecto=sin_publicar, avance_reportado=90)  # borrador
    desde_tareas = ProyectoFactory(avance_reportado=33, avance_desde_tareas=True)
    _publicado(desde_tareas, 80, 1)
    sin_seguimientos = ProyectoFactory(avance_reportado=5)

    reparar_avance(apps, None)

    assert _avance(sin_publicar) == Decimal("15")
    assert _avance(desde_tareas) == Decimal("33")
    assert _avance(sin_seguimientos) == Decimal("5")
