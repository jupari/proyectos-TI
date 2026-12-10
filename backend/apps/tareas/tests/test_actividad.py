"""Comentarios y hilo de actividad de una tarea (fase 17, fase 6)."""

import datetime

import pytest
from rest_framework.test import APIClient

from apps.core.choices import EstadoProyecto, EstadoTarea
from apps.ejecucion import trabajo
from apps.proyectos.tests.factories import ProyectoFactory
from apps.recursos.tests.factories import (
    AsignacionRecursoFactory,
    RecursoFactory,
    TarifaRecursoFactory,
)
from apps.tareas.models import ComentarioTarea
from apps.tareas.services import cambiar_estado_tarea
from apps.tareas.tests.factories import TareaFactory
from conftest import crear_usuario_con_rol

pytestmark = pytest.mark.django_db

DIA = datetime.date(2026, 3, 2)


@pytest.fixture
def cliente():
    return APIClient()


@pytest.fixture
def esc(roles):
    lider = crear_usuario_con_rol("LIDER")
    proyecto = ProyectoFactory(estado=EstadoProyecto.EJECUCION, gerente=lider)
    usuario = crear_usuario_con_rol("RECURSO")
    recurso = RecursoFactory(usuario=usuario)
    TarifaRecursoFactory(recurso=recurso, valor_hora=70000)
    AsignacionRecursoFactory(proyecto=proyecto, recurso=recurso)
    colega_usuario = crear_usuario_con_rol("RECURSO")
    colega = RecursoFactory(usuario=colega_usuario)
    TarifaRecursoFactory(recurso=colega, valor_hora=70000)
    AsignacionRecursoFactory(proyecto=proyecto, recurso=colega)
    tarea = TareaFactory(proyecto=proyecto, responsable=recurso, horas_estimadas=40)
    return {
        "lider": lider,
        "proyecto": proyecto,
        "usuario": usuario,
        "recurso": recurso,
        "colega": colega_usuario,
        "colega_recurso": colega,
        "tarea": tarea,
        "pmo": crear_usuario_con_rol("PMO"),
        "consulta": crear_usuario_con_rol("CONSULTA"),
    }


def _url(esc, sufijo=""):
    return f"/api/v1/tareas/{esc['tarea'].id}/{sufijo}"


def _comentar(cliente, esc, quien, texto="Primer avance"):
    cliente.force_authenticate(user=esc[quien])
    return cliente.post(_url(esc, "comentarios/"), {"texto": texto}, format="json")


# --- comentarios ---------------------------------------------------------------


def test_un_recurso_comenta_una_tarea_aunque_no_sea_suya(esc, cliente):
    respuesta = _comentar(cliente, esc, "colega")
    assert respuesta.status_code == 201
    assert respuesta.data["texto"] == "Primer avance"
    assert respuesta.data["puede_editar"] is True
    assert ComentarioTarea.objects.filter(tarea=esc["tarea"]).count() == 1


def test_el_comentario_no_puede_estar_vacio_ni_ser_enorme(esc, cliente):
    assert _comentar(cliente, esc, "usuario", "   ").status_code == 400
    assert _comentar(cliente, esc, "usuario", "x" * 4001).status_code == 400


def test_consulta_no_comenta_pero_si_lee(esc, cliente):
    _comentar(cliente, esc, "usuario")
    assert _comentar(cliente, esc, "consulta").status_code == 403
    cliente.force_authenticate(user=esc["consulta"])
    lista = cliente.get(_url(esc, "comentarios/"))
    assert lista.status_code == 200
    assert [c["texto"] for c in lista.data] == ["Primer avance"]


def test_quien_no_ve_la_tarea_no_puede_comentarla(esc, cliente, roles):
    ajeno = crear_usuario_con_rol("RECURSO")
    RecursoFactory(usuario=ajeno)
    assert _comentar(cliente, {**esc, "ajeno": ajeno}, "ajeno").status_code == 404


def test_solo_el_autor_edita_su_comentario(esc, cliente):
    creado = _comentar(cliente, esc, "usuario").data

    cliente.force_authenticate(user=esc["colega"])
    url = _url(esc, f"comentarios/{creado['id']}/")
    ajeno = cliente.patch(url, {"texto": "Cambio"}, format="json")
    assert ajeno.status_code == 403

    cliente.force_authenticate(user=esc["usuario"])
    propio = cliente.patch(url, {"texto": "Corregido"}, format="json")
    assert propio.status_code == 200
    assert propio.data["texto"] == "Corregido"
    assert propio.data["editado_en"] is not None


def test_el_autor_y_la_pmo_eliminan_pero_otro_recurso_no(esc, cliente):
    creado = _comentar(cliente, esc, "usuario").data
    url = _url(esc, f"comentarios/{creado['id']}/")

    cliente.force_authenticate(user=esc["colega"])
    assert cliente.delete(url).status_code == 403

    cliente.force_authenticate(user=esc["pmo"])
    assert cliente.delete(url).status_code == 204
    assert ComentarioTarea.objects.get(pk=creado["id"]).activo is False

    cliente.force_authenticate(user=esc["usuario"])
    assert cliente.get(_url(esc, "comentarios/")).data == []
    assert cliente.delete(url).status_code == 404


def test_un_comentario_inexistente_o_con_id_invalido_da_404(esc, cliente):
    cliente.force_authenticate(user=esc["usuario"])
    url = _url(esc, "comentarios/no-es-un-uuid/")
    assert cliente.patch(url, {"texto": "x"}, format="json").status_code == 404


# --- actividad -------------------------------------------------------------------


def _tipos(respuesta):
    return [i["tipo"] for i in respuesta.data]


def test_la_actividad_mezcla_comentarios_tiempo_y_cambios_de_estado(esc, cliente):
    _comentar(cliente, esc, "usuario", "Empecé")
    trabajo.registrar_trabajo(
        esc["tarea"], esc["recurso"], DIA, 2, esc["usuario"], comentario="Análisis"
    )
    cambiar_estado_tarea(esc["tarea"], EstadoTarea.BLOQUEADA, esc["lider"], nota="Falta acceso")

    cliente.force_authenticate(user=esc["lider"])
    respuesta = cliente.get(_url(esc, "actividad/"))

    assert respuesta.status_code == 200
    tipos = _tipos(respuesta)
    assert {"COMENTARIO", "TIEMPO", "ESTADO"} <= set(tipos)
    estado = next(i for i in respuesta.data if i["tipo"] == "ESTADO" and i["a"] == "BLOQUEADA")
    assert estado["texto"] == "Falta acceso"
    tiempo = next(i for i in respuesta.data if i["tipo"] == "TIEMPO")
    assert tiempo["horas"] == "2.00"
    assert tiempo["texto"] == "Análisis"
    fechas = [i["fecha"] for i in respuesta.data]
    assert fechas == sorted(fechas, reverse=True)


def test_un_recurso_solo_ve_su_propio_tiempo_en_la_actividad(esc, cliente):
    trabajo.registrar_trabajo(esc["tarea"], esc["recurso"], DIA, 2, esc["usuario"])
    trabajo.registrar_trabajo(esc["tarea"], esc["colega_recurso"], DIA, 3, esc["colega"])

    cliente.force_authenticate(user=esc["usuario"])
    propio = [i for i in cliente.get(_url(esc, "actividad/")).data if i["tipo"] == "TIEMPO"]
    assert [i["horas"] for i in propio] == ["2.00"]

    cliente.force_authenticate(user=esc["lider"])
    todo = [i for i in cliente.get(_url(esc, "actividad/")).data if i["tipo"] == "TIEMPO"]
    assert sorted(i["horas"] for i in todo) == ["2.00", "3.00"]


def test_un_cambio_de_datos_aparece_pero_no_el_ruido_del_sistema(esc, cliente):
    tarea = esc["tarea"]
    tarea.nombre = "Nombre nuevo"
    tarea.save()
    trabajo.registrar_trabajo(tarea, esc["recurso"], DIA, 2, esc["usuario"])  # recalcula horas

    cliente.force_authenticate(user=esc["lider"])
    cambios = [i for i in cliente.get(_url(esc, "actividad/")).data if i["tipo"] == "CAMBIO"]

    campos = {c["campo"] for i in cambios for c in i["cambios"]}
    assert "Nombre" in campos
    assert not campos & {"Horas ejecutadas", "Avance", "Estado"}


def test_los_comentarios_eliminados_no_salen_en_la_actividad(esc, cliente):
    creado = _comentar(cliente, esc, "usuario").data
    cliente.delete(_url(esc, f"comentarios/{creado['id']}/"))

    cliente.force_authenticate(user=esc["lider"])
    assert "COMENTARIO" not in _tipos(cliente.get(_url(esc, "actividad/")))


def test_el_detalle_de_la_tarea_incluye_el_tiempo_restante(esc, cliente):
    trabajo.registrar_trabajo(
        esc["tarea"], esc["recurso"], DIA, 2, esc["usuario"], horas_restantes=6
    )
    cliente.force_authenticate(user=esc["lider"])

    detalle = cliente.get(f"/api/v1/tareas/{esc['tarea'].id}/")

    assert detalle.status_code == 200
    assert detalle.data["horas_restantes"] == "6.00"
