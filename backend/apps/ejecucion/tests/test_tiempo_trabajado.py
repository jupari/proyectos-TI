"""Tiempo trabajado por día y actividad de un proyecto (pestaña «Métricas», fase 17)."""

import datetime

import pytest
from rest_framework.test import APIClient

from apps.core.choices import EstadoProyecto, OrigenRegistro, Periodicidad
from apps.ejecucion.models import RegistroTrabajo
from apps.ejecucion.tests.factories import RegistroEjecucionFactory
from apps.proyectos.tests.factories import ProyectoFactory
from apps.recursos.tests.factories import AsignacionRecursoFactory, RecursoFactory
from apps.tareas.tests.factories import TareaFactory
from conftest import crear_usuario_con_rol

pytestmark = pytest.mark.django_db

D1 = datetime.date(2026, 3, 2)
D2 = datetime.date(2026, 3, 3)
D3 = datetime.date(2026, 3, 9)


def _url(proyecto):
    return f"/api/v1/proyectos/{proyecto.id}/tiempo-trabajado/"


@pytest.fixture
def cliente():
    return APIClient()


@pytest.fixture
def esc(roles):
    lider = crear_usuario_con_rol("LIDER")
    proyecto = ProyectoFactory(estado=EstadoProyecto.EJECUCION, gerente=lider)
    ana_u = crear_usuario_con_rol("RECURSO")
    ana = RecursoFactory(usuario=ana_u, nombre="Ana Pérez")
    beto_u = crear_usuario_con_rol("RECURSO")
    beto = RecursoFactory(usuario=beto_u, nombre="Beto Ruiz")
    for r in (ana, beto):
        AsignacionRecursoFactory(proyecto=proyecto, recurso=r)
    t1 = TareaFactory(proyecto=proyecto, responsable=ana, codigo="T-1", nombre="Diseño")
    t2 = TareaFactory(proyecto=proyecto, responsable=beto, codigo="T-2", nombre="Pruebas")

    # Tablero: detalle del tiempo (lo que cuenta) y su consolidado (que se omite).
    RegistroTrabajo.objects.create(
        tarea=t1, recurso=ana, fecha=D1, horas=3, comentario="Maquetación"
    )
    RegistroTrabajo.objects.create(tarea=t1, recurso=ana, fecha=D1, horas=2, comentario="Ajustes")
    RegistroEjecucionFactory(
        proyecto=proyecto,
        recurso=ana,
        tarea=t1,
        periodo_inicio=D1,
        periodo_fin=D1,
        horas=5,
        origen=OrigenRegistro.TABLERO,
    )
    # Jira/Tempo y carga manual de otra persona, otro día.
    RegistroEjecucionFactory(
        proyecto=proyecto,
        recurso=beto,
        tarea=t2,
        periodo_inicio=D2,
        periodo_fin=D2,
        horas=6,
        origen=OrigenRegistro.JIRA,
        descripcion="Pruebas de regresión",
    )
    RegistroEjecucionFactory(
        proyecto=proyecto,
        recurso=ana,
        tarea=None,
        periodo_inicio=D3,
        periodo_fin=D3,
        horas=4,
        origen=OrigenRegistro.MANUAL,
        descripcion="Reunión de equipo",
    )
    return {
        "lider": lider,
        "proyecto": proyecto,
        "ana": ana,
        "ana_u": ana_u,
        "beto": beto,
        "beto_u": beto_u,
    }


def _pedir(cliente, esc, usuario, **parametros):
    cliente.force_authenticate(user=esc[usuario])
    parametros.setdefault("desde", "2026-03-01")
    parametros.setdefault("hasta", "2026-03-31")
    return cliente.get(_url(esc["proyecto"]), parametros)


def test_el_gestor_ve_las_horas_por_dia_y_las_actividades(esc, cliente):
    respuesta = _pedir(cliente, esc, "lider")

    assert respuesta.status_code == 200
    datos = respuesta.data
    # Lo del consolidado del tablero no se cuenta dos veces: 5 + 6 + 4.
    assert datos["total_horas"] == 15
    assert datos["dias_con_horas"] == 3
    assert [d["fecha"] for d in datos["dias"]] == ["2026-03-09", "2026-03-03", "2026-03-02"]

    dia1 = datos["dias"][2]
    assert dia1["horas"] == 5
    persona = dia1["recursos"][0]
    assert persona["recurso_nombre"] == "Ana Pérez"
    assert persona["horas"] == 5
    assert [(a["horas"], a["comentario"]) for a in persona["actividades"]] == [
        (3.0, "Maquetación"),
        (2.0, "Ajustes"),
    ]
    assert persona["actividades"][0]["tarea_codigo"] == "T-1"
    assert persona["actividades"][0]["origen"] == "TABLERO"

    jira = datos["dias"][1]["recursos"][0]["actividades"][0]
    assert jira["origen_etiqueta"] == "Jira/Tempo"
    assert jira["comentario"] == "Pruebas de regresión"

    sin_tarea = datos["dias"][0]["recursos"][0]["actividades"][0]
    assert sin_tarea["tarea_nombre"] == "Sin tarea asociada"
    assert sin_tarea["origen_etiqueta"] == "Manual"

    assert [(r["recurso_nombre"], r["horas"], r["dias"]) for r in datos["por_recurso"]] == [
        ("Ana Pérez", 9, 2),
        ("Beto Ruiz", 6, 1),
    ]
    assert datos["puede_filtrar_recurso"] is True
    assert {r["nombre"] for r in datos["recursos"]} == {"Ana Pérez", "Beto Ruiz"}


def test_el_gestor_filtra_por_recurso_y_la_lista_conserva_a_todos(esc, cliente):
    respuesta = _pedir(cliente, esc, "lider", recurso=str(esc["beto"].id))

    assert respuesta.data["total_horas"] == 6
    assert [r["recurso_nombre"] for d in respuesta.data["dias"] for r in d["recursos"]] == [
        "Beto Ruiz"
    ]
    assert len(respuesta.data["recursos"]) == 2


def test_el_recurso_solo_ve_su_propio_tiempo_aunque_pida_otro(esc, cliente):
    respuesta = _pedir(cliente, esc, "ana_u", recurso=str(esc["beto"].id))

    assert respuesta.status_code == 200
    datos = respuesta.data
    assert datos["puede_filtrar_recurso"] is False
    assert datos["recurso_aplicado"] == str(esc["ana"].id)
    assert datos["total_horas"] == 9
    assert {r["recurso_nombre"] for d in datos["dias"] for r in d["recursos"]} == {"Ana Pérez"}
    assert [r["nombre"] for r in datos["recursos"]] == ["Ana Pérez"]


def test_el_rango_de_fechas_acota_los_dias(esc, cliente):
    respuesta = _pedir(cliente, esc, "lider", desde="2026-03-03", hasta="2026-03-03")

    assert [d["fecha"] for d in respuesta.data["dias"]] == ["2026-03-03"]
    assert respuesta.data["total_horas"] == 6


def test_los_registros_semanales_salen_como_periodos(esc, cliente):
    RegistroEjecucionFactory(
        proyecto=esc["proyecto"],
        recurso=esc["beto"],
        tarea=None,
        periodicidad=Periodicidad.SEMANAL,
        periodo_inicio=datetime.date(2026, 3, 16),
        periodo_fin=datetime.date(2026, 3, 22),
        horas=30,
        origen=OrigenRegistro.MANUAL,
    )

    datos = _pedir(cliente, esc, "lider").data

    assert datos["total_horas"] == 15  # no se reparte por día
    assert len(datos["periodos"]) == 1
    assert datos["periodos"][0]["horas"] == 30
    assert datos["periodos"][0]["periodicidad"] == "SEMANAL"


def test_fechas_invalidas_se_rechazan(esc, cliente):
    assert _pedir(cliente, esc, "lider", desde="ayer").status_code == 400
    assert _pedir(cliente, esc, "lider", desde="2026-03-10", hasta="2026-03-01").status_code == 400
    assert _pedir(cliente, esc, "lider", desde="2020-01-01", hasta="2026-03-01").status_code == 400


def test_un_recurso_ajeno_al_proyecto_recibe_404(esc, cliente):
    ajeno = crear_usuario_con_rol("RECURSO")
    RecursoFactory(usuario=ajeno)
    cliente.force_authenticate(user=ajeno)

    assert cliente.get(_url(esc["proyecto"])).status_code == 404


def test_sin_sesion_se_rechaza(esc, cliente):
    assert cliente.get(_url(esc["proyecto"])).status_code in (401, 403)
