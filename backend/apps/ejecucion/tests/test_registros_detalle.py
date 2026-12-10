"""Bandeja de aprobación (fase 17, fase 5): detalle del tiempo registrado y posibles duplicados
entre el tablero y Jira/Tempo."""

import datetime

import pytest
from rest_framework.test import APIClient

from apps.core.choices import EstadoAprobacion, EstadoProyecto, OrigenRegistro, Periodicidad
from apps.ejecucion import trabajo
from apps.ejecucion.models import RegistroEjecucion
from apps.ejecucion.tests.factories import RegistroEjecucionFactory
from apps.proyectos.tests.factories import ProyectoFactory
from apps.recursos.tests.factories import (
    AsignacionRecursoFactory,
    RecursoFactory,
    TarifaRecursoFactory,
)
from apps.tareas.tests.factories import TareaFactory
from conftest import crear_usuario_con_rol

pytestmark = pytest.mark.django_db

DIA = datetime.date(2026, 3, 2)


@pytest.fixture
def esc(roles):
    usuario = crear_usuario_con_rol("RECURSO")
    recurso = RecursoFactory(usuario=usuario)
    TarifaRecursoFactory(recurso=recurso, valor_hora=70000)
    lider = crear_usuario_con_rol("LIDER")
    proyecto = ProyectoFactory(estado=EstadoProyecto.EJECUCION, gerente=lider)
    AsignacionRecursoFactory(proyecto=proyecto, recurso=recurso)
    tarea = TareaFactory(proyecto=proyecto, responsable=recurso, horas_estimadas=40)
    return {
        "usuario": usuario,
        "recurso": recurso,
        "lider": lider,
        "proyecto": proyecto,
        "tarea": tarea,
    }


def _listar(lider):
    cliente = APIClient()
    cliente.force_authenticate(user=lider)
    respuesta = cliente.get("/api/v1/registros-ejecucion/", {"page_size": 50})
    assert respuesta.status_code == 200
    return {r["id"]: r for r in respuesta.data["results"]}


def _tempo_semanal(esc, **extra):
    """Registro de Jira/Tempo de la semana que contiene `DIA` (otra clave que la del tablero)."""
    return RegistroEjecucionFactory(
        proyecto=esc["proyecto"],
        recurso=esc["recurso"],
        tarea=esc["tarea"],
        periodicidad=Periodicidad.SEMANAL,
        periodo_inicio=DIA,
        periodo_fin=DIA + datetime.timedelta(days=6),
        origen=OrigenRegistro.JIRA,
        **extra,
    )


def _registrar(esc, horas, fecha=DIA, comentario=""):
    return trabajo.registrar_trabajo(
        esc["tarea"], esc["recurso"], fecha, horas, esc["usuario"], comentario=comentario
    )[0]


def test_el_consolidado_trae_el_detalle_del_tiempo_registrado(esc):
    _registrar(esc, 2, comentario="Análisis")
    _registrar(esc, 1.5, comentario="Pruebas")

    registro = RegistroEjecucion.objects.get(origen=OrigenRegistro.TABLERO)
    datos = _listar(esc["lider"])[str(registro.id)]

    assert [(t["horas"], t["comentario"]) for t in datos["trabajos"]] == [
        ("2.00", "Análisis"),
        ("1.50", "Pruebas"),
    ]
    assert datos["posible_duplicado"] is False


def test_un_registro_manual_no_trae_detalle(esc):
    manual = RegistroEjecucionFactory(
        proyecto=esc["proyecto"],
        recurso=esc["recurso"],
        tarea=esc["tarea"],
        periodo_inicio=DIA,
        periodo_fin=DIA,
        estado_aprobacion=EstadoAprobacion.BORRADOR,
    )
    assert _listar(esc["lider"])[str(manual.id)]["trabajos"] == []


def test_tablero_y_jira_sobre_la_misma_tarea_y_dia_se_marcan_como_posible_duplicado(esc):
    _registrar(esc, 2)
    jira = _tempo_semanal(esc, estado_aprobacion=EstadoAprobacion.ENVIADO)
    tablero = RegistroEjecucion.objects.get(origen=OrigenRegistro.TABLERO)

    registros = _listar(esc["lider"])
    assert registros[str(tablero.id)]["posible_duplicado"] is True
    assert registros[str(jira.id)]["posible_duplicado"] is True


def test_otro_dia_u_otra_tarea_no_es_duplicado(esc):
    _registrar(esc, 2)
    RegistroEjecucionFactory(
        proyecto=esc["proyecto"],
        recurso=esc["recurso"],
        tarea=esc["tarea"],
        periodo_inicio=DIA + datetime.timedelta(days=7),
        periodo_fin=DIA + datetime.timedelta(days=13),
        periodicidad=Periodicidad.SEMANAL,
        origen=OrigenRegistro.JIRA,
    )
    otra = TareaFactory(proyecto=esc["proyecto"], responsable=esc["recurso"])
    RegistroEjecucionFactory(
        proyecto=esc["proyecto"],
        recurso=esc["recurso"],
        tarea=otra,
        periodo_inicio=DIA,
        periodo_fin=DIA,
        origen=OrigenRegistro.JIRA,
    )

    assert not any(r["posible_duplicado"] for r in _listar(esc["lider"]).values())


def test_un_registro_de_jira_rechazado_no_cuenta_como_duplicado(esc):
    _registrar(esc, 2)
    _tempo_semanal(esc, estado_aprobacion=EstadoAprobacion.RECHAZADO)
    tablero = RegistroEjecucion.objects.get(origen=OrigenRegistro.TABLERO)

    assert _listar(esc["lider"])[str(tablero.id)]["posible_duplicado"] is False
