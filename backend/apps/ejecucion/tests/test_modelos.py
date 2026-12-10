import datetime

import pytest
from django.db import IntegrityError, transaction

from apps.ejecucion.models import RegistroEjecucion
from apps.ejecucion.tests.factories import RegistroEjecucionFactory
from apps.tareas.tests.factories import TareaFactory

pytestmark = pytest.mark.django_db


def test_registro_ejecucion_duplicado_falla():
    """Misma tupla (recurso, proyecto, tarea, periodicidad, periodo_inicio) no se repite.

    Se fija una `tarea` concreta (no null): Postgres no considera dos NULL
    iguales para una restricción UNIQUE, así que con `tarea=None` el
    constraint nunca se dispararía.
    """
    tarea = TareaFactory()
    primero = RegistroEjecucionFactory(
        proyecto=tarea.proyecto,
        tarea=tarea,
        periodicidad="DIARIA",
        periodo_inicio=datetime.date(2026, 2, 2),
        periodo_fin=datetime.date(2026, 2, 2),
        estado_aprobacion="BORRADOR",
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        # Se usa el modelo directamente (no la factory) para forzar el INSERT
        # duplicado; la factory resolvería esta misma llamada con get_or_create.
        RegistroEjecucion.objects.create(
            recurso=primero.recurso,
            proyecto=primero.proyecto,
            tarea=primero.tarea,
            periodicidad="DIARIA",
            periodo_inicio=datetime.date(2026, 2, 2),
            periodo_fin=datetime.date(2026, 2, 2),
            horas=4,
            valor_hora_aplicado=70000,
        )


def test_dia_aprobado_admite_mas_registros_pero_no_dos_abiertos():
    """Fase 17: sobre un día ya aprobado se registra más tiempo en otro registro, que queda
    abierto hasta aprobarse; lo que no se admite es duplicar registros abiertos."""
    tarea = TareaFactory()
    datos = dict(
        proyecto=tarea.proyecto,
        tarea=tarea,
        periodicidad="DIARIA",
        periodo_inicio=datetime.date(2026, 2, 3),
        periodo_fin=datetime.date(2026, 2, 3),
        valor_hora_aplicado=70000,
    )
    aprobado = RegistroEjecucionFactory(**datos, estado_aprobacion="APROBADO")
    RegistroEjecucion.objects.create(recurso=aprobado.recurso, horas=2, **datos)
    RegistroEjecucion.objects.create(
        recurso=aprobado.recurso, horas=1, estado_aprobacion="APROBADO", **datos
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        RegistroEjecucion.objects.create(recurso=aprobado.recurso, horas=3, **datos)


def test_registro_ejecucion_horas_no_positivas_falla():
    with pytest.raises(IntegrityError), transaction.atomic():
        RegistroEjecucionFactory(horas=0)
