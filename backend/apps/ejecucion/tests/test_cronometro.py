"""Cronómetro del tablero (fase 17, fase 10): iniciar, consultar, detener y registrar."""

import datetime

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.choices import EstadoProyecto, EstadoTarea, OrigenTrabajo
from apps.ejecucion.models import CronometroTrabajo, RegistroTrabajo
from apps.proyectos.tests.factories import ProyectoFactory
from apps.recursos.tests.factories import (
    AsignacionRecursoFactory,
    RecursoFactory,
    TarifaRecursoFactory,
)
from apps.tareas.tests.factories import TareaFactory
from conftest import crear_usuario_con_rol

pytestmark = pytest.mark.django_db

URL = "/api/v1/cronometro/"
URL_DETENER = "/api/v1/cronometro/detener/"


@pytest.fixture
def cliente():
    return APIClient()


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


def _iniciar(cliente, esc, tarea=None, quien="usuario"):
    cliente.force_authenticate(user=esc[quien])
    return cliente.post(URL, {"tarea": str((tarea or esc["tarea"]).id)}, format="json")


def _retroceder(esc, **delta):
    """Hace como si el cronómetro se hubiera iniciado hace `delta`."""
    CronometroTrabajo.objects.filter(recurso=esc["recurso"]).update(
        iniciado_en=timezone.now() - datetime.timedelta(**delta)
    )


def test_el_recurso_inicia_el_cronometro_y_lo_consulta(esc, cliente):
    respuesta = _iniciar(cliente, esc)

    assert respuesta.status_code == 201
    datos = respuesta.data["cronometro"]
    assert datos["tarea"] == str(esc["tarea"].id)
    assert datos["tarea_codigo"] == esc["tarea"].codigo
    assert datos["proyecto_codigo"] == esc["proyecto"].codigo

    consulta = cliente.get(URL)
    assert consulta.status_code == 200
    assert consulta.data["cronometro"]["tarea"] == str(esc["tarea"].id)
    assert consulta.data["cronometro"]["segundos"] >= 0


def test_sin_cronometro_la_consulta_devuelve_nulo(esc, cliente):
    cliente.force_authenticate(user=esc["usuario"])

    assert cliente.get(URL).data == {"cronometro": None}


def test_solo_hay_un_cronometro_por_recurso(esc, cliente):
    otra = TareaFactory(proyecto=esc["proyecto"], responsable=esc["recurso"])
    assert _iniciar(cliente, esc).status_code == 201

    segundo = _iniciar(cliente, esc, tarea=otra)

    assert segundo.status_code == 409
    assert esc["tarea"].codigo in str(segundo.data)
    assert CronometroTrabajo.objects.filter(recurso=esc["recurso"]).count() == 1


def test_un_recurso_no_inicia_el_cronometro_en_una_tarea_ajena(esc, cliente):
    ajena = TareaFactory(proyecto=esc["proyecto"], responsable=RecursoFactory())

    assert _iniciar(cliente, esc, tarea=ajena).status_code == 403
    assert not CronometroTrabajo.objects.exists()


def test_no_se_inicia_en_una_tarea_cancelada_ni_en_una_inexistente(esc, cliente):
    cancelada = TareaFactory(
        proyecto=esc["proyecto"], responsable=esc["recurso"], estado=EstadoTarea.CANCELADA
    )
    assert _iniciar(cliente, esc, tarea=cancelada).status_code == 400

    cliente.force_authenticate(user=esc["usuario"])
    inexistente = cliente.post(
        URL, {"tarea": "00000000-0000-0000-0000-000000000000"}, format="json"
    )
    assert inexistente.status_code == 400


def test_el_lider_inicia_el_cronometro_en_su_proyecto_si_tiene_recurso(esc, cliente):
    RecursoFactory(usuario=esc["lider"])

    respuesta = _iniciar(cliente, esc, quien="lider")

    assert respuesta.status_code == 201


def test_un_usuario_sin_recurso_no_puede_iniciar_ni_detener(esc, cliente):
    assert _iniciar(cliente, esc, quien="lider").status_code == 400  # LIDER sin recurso

    cliente.force_authenticate(user=esc["lider"])
    assert cliente.post(URL_DETENER).status_code == 400
    assert cliente.get(URL).data == {"cronometro": None}


def test_consulta_puede_leer_pero_no_iniciar(esc, cliente):
    consulta = crear_usuario_con_rol("CONSULTA")
    cliente.force_authenticate(user=consulta)

    assert cliente.get(URL).status_code == 200
    assert cliente.post(URL, {"tarea": str(esc["tarea"].id)}, format="json").status_code == 403


def test_hay_que_iniciar_sesion(cliente):
    assert cliente.get(URL).status_code in (401, 403)


def test_detener_devuelve_lo_medido_y_borra_el_cronometro(esc, cliente):
    _iniciar(cliente, esc)
    _retroceder(esc, minutes=89, seconds=30)  # se redondea a 90 minutos

    respuesta = cliente.post(URL_DETENER)

    assert respuesta.status_code == 200
    assert respuesta.data["horas"] == 1.5
    assert respuesta.data["tarea"] == str(esc["tarea"].id)
    assert respuesta.data["recortado"] is False
    inicio = timezone.localtime(timezone.now() - datetime.timedelta(minutes=90))
    assert respuesta.data["fecha"] == inicio.date().isoformat()
    assert len(respuesta.data["hora_inicio"]) == 5
    assert cliente.get(URL).data == {"cronometro": None}


def test_detener_cuenta_minutos_completos_hacia_arriba_con_minimo_de_uno(esc, cliente):
    _iniciar(cliente, esc)
    assert cliente.post(URL_DETENER).data["horas"] == 0.02  # menos de un minuto = 1 min

    _iniciar(cliente, esc)
    _retroceder(esc, minutes=10, seconds=5)
    assert cliente.post(URL_DETENER).data["horas"] == 0.18  # 11 min


def test_detener_recorta_a_24_horas_un_cronometro_olvidado(esc, cliente):
    _iniciar(cliente, esc)
    _retroceder(esc, hours=30)

    respuesta = cliente.post(URL_DETENER)

    assert respuesta.data["horas"] == 24
    assert respuesta.data["recortado"] is True


def test_detener_sin_cronometro_da_404(esc, cliente):
    cliente.force_authenticate(user=esc["usuario"])

    assert cliente.post(URL_DETENER).status_code == 404


def test_descartar_borra_el_cronometro_sin_registrar_tiempo(esc, cliente):
    _iniciar(cliente, esc)

    assert cliente.delete(URL).status_code == 204
    assert cliente.get(URL).data == {"cronometro": None}
    assert cliente.delete(URL).status_code == 204  # repetirlo no falla
    assert not RegistroTrabajo.objects.exists()


def test_el_tiempo_del_cronometro_se_registra_con_su_origen(esc, cliente):
    _iniciar(cliente, esc)
    _retroceder(esc, minutes=60)
    medido = cliente.post(URL_DETENER).data

    respuesta = cliente.post(
        "/api/v1/registros-trabajo/",
        {
            "tarea": medido["tarea"],
            "fecha": medido["fecha"],
            "horas": medido["horas"],
            "hora_inicio": medido["hora_inicio"],
            "comentario": "Con cronómetro",
            "origen": "CRONOMETRO",
        },
        format="json",
    )

    assert respuesta.status_code == 201
    trabajo = RegistroTrabajo.objects.get(pk=respuesta.data["id"])
    assert trabajo.origen == OrigenTrabajo.CRONOMETRO
    assert trabajo.hora_inicio is not None


def test_el_origen_por_defecto_es_tablero_y_uno_invalido_se_rechaza(esc, cliente):
    cliente.force_authenticate(user=esc["usuario"])
    base = {"tarea": str(esc["tarea"].id), "fecha": timezone.localdate().isoformat(), "horas": 1}

    creado = cliente.post("/api/v1/registros-trabajo/", base, format="json")
    assert creado.status_code == 201
    assert creado.data["origen"] == OrigenTrabajo.TABLERO

    invalido = cliente.post(
        "/api/v1/registros-trabajo/", {**base, "origen": "MAGIA"}, format="json"
    )
    assert invalido.status_code == 400
