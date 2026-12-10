"""Sprints y backlog de un proyecto Scrum (fase 17, fase 7)."""

import datetime

import pytest
from rest_framework.test import APIClient

from apps.core.choices import EstadoSprint, EstadoTarea, OrigenSprint, TipoTablero
from apps.proyectos.tests.factories import ProyectoFactory
from apps.recursos.tests.factories import AsignacionRecursoFactory, RecursoFactory
from apps.tareas.models import Sprint, Tarea
from apps.tareas.tests.factories import TareaFactory
from conftest import crear_usuario_con_rol

pytestmark = pytest.mark.django_db


@pytest.fixture
def cliente():
    return APIClient()


@pytest.fixture
def esc(roles):
    lider = crear_usuario_con_rol("LIDER")
    proyecto = ProyectoFactory(gerente=lider)
    tablero = proyecto.tablero
    tablero.tipo = TipoTablero.SCRUM
    tablero.save()
    usuario = crear_usuario_con_rol("RECURSO")
    recurso = RecursoFactory(usuario=usuario)
    AsignacionRecursoFactory(proyecto=proyecto, recurso=recurso)
    return {
        "lider": lider,
        "proyecto": proyecto,
        "usuario": usuario,
        "pmo": crear_usuario_con_rol("PMO"),
        "otro_lider": crear_usuario_con_rol("LIDER"),
    }


def _p(esc, sufijo=""):
    return f"/api/v1/proyectos/{esc['proyecto'].id}/{sufijo}"


def _crear(cliente, esc, nombre="Sprint 1", quien="lider", **extra):
    cliente.force_authenticate(user=esc[quien])
    return cliente.post(_p(esc, "sprints/"), {"nombre": nombre, **extra}, format="json")


def _asignar(cliente, esc, tareas, sprint, quien="lider"):
    cliente.force_authenticate(user=esc[quien])
    return cliente.post(
        _p(esc, "sprints/asignar/"),
        {"tareas": [str(t.id) for t in tareas], "sprint": sprint},
        format="json",
    )


def _accion(cliente, esc, sprint_id, accion, cuerpo=None, quien="lider"):
    cliente.force_authenticate(user=esc[quien])
    return cliente.post(f"/api/v1/sprints/{sprint_id}/{accion}/", cuerpo or {}, format="json")


def _sprint_con_tareas(cliente, esc, n=2, **extra):
    sprint = _crear(cliente, esc, **extra).data
    tareas = [
        TareaFactory(proyecto=esc["proyecto"], horas_estimadas=10, estado=EstadoTarea.PENDIENTE)
        for _ in range(n)
    ]
    assert _asignar(cliente, esc, tareas, sprint["id"]).status_code == 200
    return sprint, tareas


# --- crear ----------------------------------------------------------------------


def test_el_gestor_crea_un_sprint_futuro_de_la_aplicacion(esc, cliente):
    respuesta = _crear(cliente, esc, meta="Entregar el login", fecha_inicio="2026-03-02")

    assert respuesta.status_code == 201
    assert respuesta.data["estado"] == EstadoSprint.FUTURO
    assert respuesta.data["origen"] == OrigenSprint.APLICACION
    assert respuesta.data["editable"] is True
    assert respuesta.data["meta"] == "Entregar el login"


def test_solo_se_crean_sprints_en_un_tablero_scrum(esc, cliente):
    tablero = esc["proyecto"].tablero
    tablero.tipo = TipoTablero.KANBAN
    tablero.save()

    assert _crear(cliente, esc).status_code == 422


def test_un_recurso_o_un_lider_ajeno_no_crean_sprints(esc, cliente):
    assert _crear(cliente, esc, quien="usuario").status_code == 403
    assert _crear(cliente, esc, quien="otro_lider").status_code == 404


def test_la_pmo_tambien_crea_sprints(esc, cliente):
    assert _crear(cliente, esc, quien="pmo").status_code == 201


def test_el_nombre_es_obligatorio_y_no_se_repite(esc, cliente):
    assert _crear(cliente, esc, nombre="  ").status_code in (400, 422)
    assert _crear(cliente, esc, nombre="Sprint 1").status_code == 201
    assert _crear(cliente, esc, nombre="sprint 1").status_code == 422


def test_la_fecha_fin_no_puede_ser_anterior_al_inicio(esc, cliente):
    respuesta = _crear(cliente, esc, fecha_inicio="2026-03-10", fecha_fin="2026-03-01")
    assert respuesta.status_code == 422


# --- asignar tareas ----------------------------------------------------------------


def test_asignar_tareas_al_sprint_y_devolverlas_al_backlog(esc, cliente):
    sprint = _crear(cliente, esc).data
    tareas = [TareaFactory(proyecto=esc["proyecto"]) for _ in range(2)]

    assert _asignar(cliente, esc, tareas, sprint["id"]).data == {"asignadas": 2}
    asignadas = Tarea.objects.filter(pk__in=[t.pk for t in tareas])
    assert all(str(t.sprint_id) == sprint["id"] for t in asignadas)

    assert _asignar(cliente, esc, tareas[:1], None).status_code == 200
    tareas[0].refresh_from_db()
    assert tareas[0].sprint_id is None


def test_una_tarea_de_jira_no_se_asigna(esc, cliente):
    sprint = _crear(cliente, esc).data
    jira = TareaFactory(proyecto=esc["proyecto"], clave_jira="ABC-1")

    respuesta = _asignar(cliente, esc, [jira], sprint["id"])

    assert respuesta.status_code == 422
    assert "Jira" in str(respuesta.data)


def test_una_tarea_terminada_no_entra_a_un_sprint(esc, cliente):
    sprint = _crear(cliente, esc).data
    hecha = TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.COMPLETADA)

    assert _asignar(cliente, esc, [hecha], sprint["id"]).status_code == 422


def test_no_se_asigna_a_un_sprint_ajeno_ni_inexistente(esc, cliente):
    otro = ProyectoFactory(gerente=esc["lider"])
    otro.tablero.tipo = TipoTablero.SCRUM
    otro.tablero.save()
    ajeno = Sprint.objects.create(proyecto=otro, nombre="Ajeno", origen=OrigenSprint.APLICACION)
    tarea = TareaFactory(proyecto=esc["proyecto"])

    assert _asignar(cliente, esc, [tarea], str(ajeno.id)).status_code == 404
    assert (
        _asignar(cliente, esc, [tarea], "00000000-0000-0000-0000-000000000000").status_code == 404
    )


def test_un_recurso_no_asigna_tareas(esc, cliente):
    sprint = _crear(cliente, esc).data
    tarea = TareaFactory(proyecto=esc["proyecto"])
    assert _asignar(cliente, esc, [tarea], sprint["id"], quien="usuario").status_code == 403


# --- iniciar --------------------------------------------------------------------


def test_no_se_inicia_un_sprint_vacio(esc, cliente):
    sprint = _crear(cliente, esc).data
    assert _accion(cliente, esc, sprint["id"], "iniciar").status_code == 422


def test_iniciar_fija_fechas_y_fotografia_las_horas_comprometidas(esc, cliente):
    sprint, _ = _sprint_con_tareas(cliente, esc, n=3)

    respuesta = _accion(cliente, esc, sprint["id"], "iniciar")

    assert respuesta.status_code == 200
    assert respuesta.data["estado"] == EstadoSprint.ACTIVO
    hoy = datetime.date.today()
    assert respuesta.data["fecha_inicio"] == hoy.isoformat()
    assert respuesta.data["fecha_fin"] == (hoy + datetime.timedelta(days=14)).isoformat()
    assert respuesta.data["horas_comprometidas"] == "30.00"


def test_solo_hay_un_sprint_activo_por_proyecto(esc, cliente):
    primero, _ = _sprint_con_tareas(cliente, esc, nombre="Uno")
    segundo, _ = _sprint_con_tareas(cliente, esc, nombre="Dos")
    assert _accion(cliente, esc, primero["id"], "iniciar").status_code == 200

    respuesta = _accion(cliente, esc, segundo["id"], "iniciar")

    assert respuesta.status_code == 422
    assert "activo" in str(respuesta.data).lower()


def test_un_sprint_de_jira_no_se_inicia_ni_se_edita(esc, cliente):
    jira = Sprint.objects.create(
        proyecto=esc["proyecto"], nombre="Sprint Jira", id_jira=7, origen=OrigenSprint.JIRA
    )
    assert _accion(cliente, esc, jira.id, "iniciar").status_code == 422
    cliente.force_authenticate(user=esc["lider"])
    assert (
        cliente.patch(f"/api/v1/sprints/{jira.id}/", {"nombre": "X"}, format="json").status_code
        == 422
    )


# --- cerrar ---------------------------------------------------------------------


def test_cerrar_devuelve_al_backlog_lo_no_terminado(esc, cliente):
    sprint, tareas = _sprint_con_tareas(cliente, esc, n=3)
    _accion(cliente, esc, sprint["id"], "iniciar")
    Tarea.objects.filter(pk=tareas[0].pk).update(estado=EstadoTarea.COMPLETADA)

    respuesta = _accion(cliente, esc, sprint["id"], "cerrar")

    assert respuesta.status_code == 200
    assert respuesta.data["completadas"] == 1
    assert respuesta.data["movidas"] == 2
    assert respuesta.data["sprint"]["estado"] == EstadoSprint.CERRADO
    assert respuesta.data["sprint"]["editable"] is False
    for t in tareas:
        t.refresh_from_db()
    assert str(tareas[0].sprint_id) == sprint["id"]  # lo terminado queda en el sprint cerrado
    assert tareas[1].sprint_id is None and tareas[2].sprint_id is None


def test_cerrar_puede_pasar_lo_pendiente_al_siguiente_sprint(esc, cliente):
    sprint, tareas = _sprint_con_tareas(cliente, esc, n=2)
    siguiente = _crear(cliente, esc, nombre="Siguiente").data
    _accion(cliente, esc, sprint["id"], "iniciar")

    respuesta = _accion(cliente, esc, sprint["id"], "cerrar", {"destino": siguiente["id"]})

    assert respuesta.status_code == 200
    assert respuesta.data["destino"]["id"] == siguiente["id"]
    for t in tareas:
        t.refresh_from_db()
        assert str(t.sprint_id) == siguiente["id"]


def test_cerrar_exige_un_sprint_en_curso_y_un_destino_valido(esc, cliente):
    sprint, _ = _sprint_con_tareas(cliente, esc)
    assert _accion(cliente, esc, sprint["id"], "cerrar").status_code == 422  # aún no inicia

    _accion(cliente, esc, sprint["id"], "iniciar")
    assert (
        _accion(cliente, esc, sprint["id"], "cerrar", {"destino": sprint["id"]}).status_code == 422
    )
    inexistente = "00000000-0000-0000-0000-000000000000"
    assert (
        _accion(cliente, esc, sprint["id"], "cerrar", {"destino": inexistente}).status_code == 404
    )

    assert _accion(cliente, esc, sprint["id"], "cerrar").status_code == 200
    assert _accion(cliente, esc, sprint["id"], "cerrar").status_code == 422  # ya cerrado


def test_no_se_mueven_tareas_de_un_sprint_cerrado(esc, cliente):
    sprint, tareas = _sprint_con_tareas(cliente, esc, n=1)
    _accion(cliente, esc, sprint["id"], "iniciar")
    Tarea.objects.filter(pk=tareas[0].pk).update(estado=EstadoTarea.COMPLETADA)
    _accion(cliente, esc, sprint["id"], "cerrar")
    nuevo = _crear(cliente, esc, nombre="Otro").data

    assert _asignar(cliente, esc, tareas, nuevo["id"]).status_code == 422


# --- editar y eliminar --------------------------------------------------------------


def test_editar_un_sprint_y_eliminar_uno_futuro(esc, cliente):
    sprint, tareas = _sprint_con_tareas(cliente, esc, n=1)
    cliente.force_authenticate(user=esc["lider"])
    editado = cliente.patch(
        f"/api/v1/sprints/{sprint['id']}/",
        {"nombre": "Renombrado", "meta": "Nueva meta"},
        format="json",
    )
    assert editado.status_code == 200
    assert editado.data["nombre"] == "Renombrado"

    assert cliente.delete(f"/api/v1/sprints/{sprint['id']}/").status_code == 204
    tareas[0].refresh_from_db()
    assert tareas[0].sprint_id is None
    assert Sprint.objects.get(pk=sprint["id"]).activo is False


def test_no_se_elimina_un_sprint_en_curso(esc, cliente):
    sprint, _ = _sprint_con_tareas(cliente, esc)
    _accion(cliente, esc, sprint["id"], "iniciar")
    cliente.force_authenticate(user=esc["lider"])
    assert cliente.delete(f"/api/v1/sprints/{sprint['id']}/").status_code == 422


# --- backlog --------------------------------------------------------------------


def test_el_backlog_agrupa_sprints_y_tareas_sin_sprint(esc, cliente):
    activo, _ = _sprint_con_tareas(cliente, esc, nombre="Activo")
    _accion(cliente, esc, activo["id"], "iniciar")
    futuro, _ = _sprint_con_tareas(cliente, esc, nombre="Futuro", n=1)
    suelta = TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.PENDIENTE)
    TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.COMPLETADA)  # terminada, sin sprint

    cliente.force_authenticate(user=esc["lider"])
    datos = cliente.get(_p(esc, "backlog/")).data

    assert [s["nombre"] for s in datos["sprints"]] == ["Activo", "Futuro"]
    assert datos["sprints"][0]["total"] == 2
    assert datos["sprints"][0]["horas_estimadas"] == "20.0"
    assert [t["id"] for t in datos["backlog"]] == [str(suelta.id)]
    assert datos["terminadas_sin_sprint"] == 1
    assert datos["tablero"]["tipo"] == "SCRUM"


def test_el_backlog_no_lista_los_sprints_cerrados(esc, cliente):
    sprint, _ = _sprint_con_tareas(cliente, esc)
    _accion(cliente, esc, sprint["id"], "iniciar")
    _accion(cliente, esc, sprint["id"], "cerrar")

    cliente.force_authenticate(user=esc["lider"])
    assert cliente.get(_p(esc, "backlog/")).data["sprints"] == []
    todos = cliente.get(_p(esc, "sprints/")).data
    assert [s["estado"] for s in todos] == [EstadoSprint.CERRADO]


def test_un_recurso_ve_el_backlog_pero_no_lo_modifica(esc, cliente):
    TareaFactory(proyecto=esc["proyecto"])
    cliente.force_authenticate(user=esc["usuario"])
    assert cliente.get(_p(esc, "backlog/")).status_code == 200


def test_reordenar_fija_el_orden_del_backlog(esc, cliente):
    a, b, c = (
        TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.PENDIENTE) for _ in range(3)
    )
    cliente.force_authenticate(user=esc["lider"])

    respuesta = cliente.post(
        _p(esc, "backlog/reordenar/"), {"tareas": [str(c.id), str(a.id), str(b.id)]}, format="json"
    )

    assert respuesta.status_code == 200
    ids = [t["id"] for t in cliente.get(_p(esc, "backlog/")).data["backlog"]]
    assert ids == [str(c.id), str(a.id), str(b.id)]


def test_reordenar_rechaza_tareas_de_otro_proyecto(esc, cliente):
    ajena = TareaFactory()
    cliente.force_authenticate(user=esc["lider"])
    respuesta = cliente.post(
        _p(esc, "backlog/reordenar/"), {"tareas": [str(ajena.id)]}, format="json"
    )
    assert respuesta.status_code == 422


def test_el_tablero_scrum_muestra_solo_el_sprint_activo(esc, cliente):
    sprint, tareas = _sprint_con_tareas(cliente, esc, n=2)
    fuera = TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.PENDIENTE)
    _accion(cliente, esc, sprint["id"], "iniciar")

    cliente.force_authenticate(user=esc["lider"])
    datos = cliente.get(_p(esc, "tablero/tarjetas/")).data
    ids = {t["id"] for c in datos["columnas"] for t in c["tarjetas"]}

    assert ids == {str(t.id) for t in tareas}
    assert str(fuera.id) not in ids
