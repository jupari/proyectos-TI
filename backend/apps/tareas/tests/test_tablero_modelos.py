"""Modelos del tablero ágil (fase 17): tablero, columnas, sprint propio y comentarios."""

import datetime

import pytest
from django.db import IntegrityError, transaction

from apps.core.choices import EstadoTarea, OrigenSprint, TipoTablero
from apps.proyectos.tests.factories import ProyectoFactory
from apps.tareas.models import ColumnaTablero, ComentarioTarea, Sprint, TableroProyecto
from apps.tareas.services import COLUMNAS_POR_DEFECTO, asegurar_tablero
from apps.tareas.tests.factories import TareaFactory

pytestmark = pytest.mark.django_db


def test_proyecto_nuevo_nace_con_tablero_kanban_y_columnas_por_defecto():
    proyecto = ProyectoFactory()
    tablero = proyecto.tablero
    assert tablero.tipo == TipoTablero.KANBAN
    assert tablero.duracion_sprint_dias == 14
    assert tablero.horas_por_jornada == 8
    columnas = list(tablero.columnas.order_by("orden"))
    assert [(c.nombre, c.estado) for c in columnas] == [
        (nombre, estado.value) for nombre, estado in COLUMNAS_POR_DEFECTO
    ]
    assert [c.orden for c in columnas] == list(range(1, len(columnas) + 1))


def test_asegurar_tablero_es_idempotente():
    proyecto = ProyectoFactory()
    primero = asegurar_tablero(proyecto)
    segundo = asegurar_tablero(proyecto)
    assert primero.pk == segundo.pk
    assert TableroProyecto.objects.filter(proyecto=proyecto).count() == 1
    assert primero.columnas.count() == len(COLUMNAS_POR_DEFECTO)


def test_columna_nombre_y_orden_son_unicos_entre_las_activas():
    tablero = ProyectoFactory().tablero
    with pytest.raises(IntegrityError), transaction.atomic():
        ColumnaTablero.objects.create(
            tablero=tablero, nombre="Por hacer", orden=99, estado=EstadoTarea.PENDIENTE
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        ColumnaTablero.objects.create(
            tablero=tablero, nombre="Otra", orden=1, estado=EstadoTarea.PENDIENTE
        )


def test_columna_desactivada_libera_su_nombre_y_orden():
    tablero = ProyectoFactory().tablero
    columna = tablero.columnas.get(orden=1)
    columna.activo = False
    columna.save()
    nueva = ColumnaTablero.objects.create(
        tablero=tablero, nombre=columna.nombre, orden=1, estado=EstadoTarea.PENDIENTE
    )
    assert nueva.pk != columna.pk


def test_varias_columnas_pueden_compartir_estado():
    tablero = ProyectoFactory().tablero
    ColumnaTablero.objects.create(
        tablero=tablero, nombre="QA", orden=50, estado=EstadoTarea.EN_REVISION
    )
    assert tablero.columnas.filter(estado=EstadoTarea.EN_REVISION).count() == 2


def test_limite_wip_debe_ser_positivo():
    tablero = ProyectoFactory().tablero
    with pytest.raises(IntegrityError), transaction.atomic():
        ColumnaTablero.objects.create(
            tablero=tablero, nombre="WIP", orden=60, estado=EstadoTarea.EN_PROGRESO, limite_wip=0
        )


@pytest.mark.parametrize(
    "campo,valor",
    [("duracion_sprint_dias", 0), ("duracion_sprint_dias", 61), ("horas_por_jornada", 0)],
)
def test_tablero_valida_duracion_de_sprint_y_jornada(campo, valor):
    tablero = ProyectoFactory().tablero
    setattr(tablero, campo, valor)
    with pytest.raises(IntegrityError), transaction.atomic():
        tablero.save()


def test_sprint_de_la_aplicacion_no_necesita_id_de_jira():
    proyecto = ProyectoFactory()
    sprint = Sprint.objects.create(
        proyecto=proyecto, nombre="Sprint 1", origen=OrigenSprint.APLICACION
    )
    # Dos sprints propios sin id de Jira no chocan entre sí.
    Sprint.objects.create(proyecto=proyecto, nombre="Sprint 2", origen=OrigenSprint.APLICACION)
    assert sprint.id_jira is None
    assert sprint.horas_comprometidas is None


def test_sprint_de_jira_exige_id_de_jira():
    with pytest.raises(IntegrityError), transaction.atomic():
        Sprint.objects.create(
            proyecto=ProyectoFactory(), nombre="Sprint X", origen=OrigenSprint.JIRA
        )


def test_sprint_por_defecto_conserva_el_origen_jira():
    sprint = Sprint.objects.create(proyecto=ProyectoFactory(), id_jira=3, nombre="Sprint 3")
    assert sprint.origen == OrigenSprint.JIRA


def test_tarea_guarda_columna_y_horas_restantes():
    tarea = TareaFactory()
    columna = tarea.proyecto.tablero.columnas.get(estado=EstadoTarea.EN_PROGRESO)
    tarea.columna = columna
    tarea.horas_restantes = datetime.timedelta(hours=3).seconds / 3600
    tarea.save()
    tarea.refresh_from_db()
    assert tarea.columna_id == columna.id
    assert float(tarea.horas_restantes) == 3.0


def test_borrar_la_columna_deja_la_tarea_sin_columna():
    tarea = TareaFactory()
    columna = tarea.proyecto.tablero.columnas.first()
    tarea.columna = columna
    tarea.save()
    columna.delete()
    tarea.refresh_from_db()
    assert tarea.columna_id is None


def test_comentario_de_tarea_se_ordena_por_fecha_de_creacion():
    tarea = TareaFactory()
    uno = ComentarioTarea.objects.create(tarea=tarea, texto="Primero")
    dos = ComentarioTarea.objects.create(tarea=tarea, texto="Segundo")
    assert list(tarea.comentarios.all()) == [uno, dos]
    assert uno.editado_en is None
