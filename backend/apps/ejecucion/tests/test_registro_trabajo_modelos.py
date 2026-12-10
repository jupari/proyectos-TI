"""`RegistroTrabajo` (fase 17): el «log work» que se consolida en un `RegistroEjecucion`."""

import datetime

import pytest
from django.db import IntegrityError, transaction

from apps.core.choices import OrigenRegistro, OrigenTrabajo
from apps.ejecucion.models import RegistroTrabajo
from apps.ejecucion.tests.factories import RegistroEjecucionFactory
from apps.recursos.tests.factories import RecursoFactory
from apps.tareas.tests.factories import TareaFactory

pytestmark = pytest.mark.django_db

FECHA = datetime.date(2026, 3, 2)


def _trabajo(**extra):
    tarea = extra.pop("tarea", None) or TareaFactory()
    recurso = extra.pop("recurso", None) or RecursoFactory()
    return RegistroTrabajo.objects.create(
        tarea=tarea, recurso=recurso, fecha=FECHA, horas=extra.pop("horas", 2), **extra
    )


def test_registro_trabajo_se_crea_con_origen_tablero_por_defecto():
    trabajo = _trabajo(comentario="Revisión del diseño")
    assert trabajo.origen == OrigenTrabajo.TABLERO
    assert trabajo.registro_id is None
    assert trabajo.comentario == "Revisión del diseño"


def test_se_pueden_registrar_varios_trabajos_el_mismo_dia_en_la_misma_tarea():
    tarea, recurso = TareaFactory(), RecursoFactory()
    _trabajo(tarea=tarea, recurso=recurso, horas=1.5)
    _trabajo(tarea=tarea, recurso=recurso, horas=2.5)
    assert RegistroTrabajo.objects.filter(tarea=tarea, recurso=recurso, fecha=FECHA).count() == 2


@pytest.mark.parametrize("horas", [0, -1, 24.5])
def test_horas_deben_ser_mayores_que_cero_y_no_pasar_de_24(horas):
    with pytest.raises(IntegrityError), transaction.atomic():
        _trabajo(horas=horas)


def test_se_consolida_en_un_registro_de_ejecucion_con_origen_tablero():
    trabajo = _trabajo()
    registro = RegistroEjecucionFactory(
        proyecto=trabajo.tarea.proyecto,
        tarea=trabajo.tarea,
        recurso=trabajo.recurso,
        periodo_inicio=FECHA,
        periodo_fin=FECHA,
        origen=OrigenRegistro.TABLERO,
        estado_aprobacion="BORRADOR",
    )
    trabajo.registro = registro
    trabajo.save()
    assert list(registro.trabajos.all()) == [trabajo]
    registro.delete()
    trabajo.refresh_from_db()
    assert trabajo.registro_id is None


def test_borrar_la_tarea_borra_sus_trabajos():
    trabajo = _trabajo()
    trabajo.tarea.delete()
    assert not RegistroTrabajo.objects.filter(pk=trabajo.pk).exists()
