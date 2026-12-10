"""Registro de tiempo del tablero (fase 17): servicio de consolidación y API."""

import datetime
from decimal import Decimal

import pytest
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.core.choices import (
    EstadoAprobacion,
    EstadoProyecto,
    EstadoTarea,
    OrigenRegistro,
)
from apps.core.exceptions import ErrorConflicto, ErrorReglaNegocio
from apps.ejecucion import services, trabajo
from apps.ejecucion.models import RegistroEjecucion, RegistroTrabajo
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
def cliente():
    return APIClient()


@pytest.fixture
def escenario(roles):
    """Un recurso con tarifa y asignación, y una tarea suya en un proyecto de ejecución."""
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


def _registrar(esc, horas=2, fecha=DIA, **extra):
    return trabajo.registrar_trabajo(
        esc["tarea"], esc["recurso"], fecha, horas, esc["usuario"], **extra
    )


def _aprobar(registro):
    aprobador = crear_usuario_con_rol("PMO")
    services.enviar(registro, aprobador)
    services.aprobar(registro, aprobador)
    registro.refresh_from_db()


# --- consolidación -------------------------------------------------------------


def test_registrar_crea_trabajo_y_consolidado_diario_en_borrador(escenario):
    registro_trabajo, avisos = _registrar(escenario, horas=3, comentario="Diseño")

    consolidado = registro_trabajo.registro
    assert consolidado.origen == OrigenRegistro.TABLERO
    assert consolidado.periodicidad == "DIARIA"
    assert (consolidado.periodo_inicio, consolidado.periodo_fin) == (DIA, DIA)
    assert consolidado.horas == Decimal("3")
    assert consolidado.costo == Decimal("210000")
    assert consolidado.estado_aprobacion == EstadoAprobacion.BORRADOR
    assert consolidado.descripcion == "Diseño"
    assert consolidado.registrado_por == escenario["usuario"]
    assert avisos == []


def test_registrar_pasa_la_tarea_pendiente_a_en_progreso(escenario):
    _registrar(escenario)
    escenario["tarea"].refresh_from_db()
    assert escenario["tarea"].estado == EstadoTarea.EN_PROGRESO
    assert escenario["tarea"].fecha_inicio_real is not None


def test_varios_trabajos_del_mismo_dia_se_suman_en_un_solo_consolidado(escenario):
    _registrar(escenario, horas=2, comentario="Análisis")
    segundo, _ = _registrar(escenario, horas=1.5, comentario="Pruebas")

    assert RegistroEjecucion.objects.filter(tarea=escenario["tarea"]).count() == 1
    consolidado = segundo.registro
    assert consolidado.horas == Decimal("3.5")
    assert consolidado.descripcion == "Análisis; Pruebas"
    assert RegistroTrabajo.objects.filter(registro=consolidado).count() == 2


def test_dia_aprobado_recibe_mas_tiempo_en_otro_consolidado(escenario):
    primero, _ = _registrar(escenario, horas=4)
    _aprobar(primero.registro)

    segundo, _ = _registrar(escenario, horas=2)

    assert segundo.registro_id != primero.registro_id
    assert segundo.registro.estado_aprobacion == EstadoAprobacion.BORRADOR
    assert segundo.registro.horas == Decimal("2")
    primero.registro.refresh_from_db()
    assert primero.registro.horas == Decimal("4")
    assert primero.registro.estado_aprobacion == EstadoAprobacion.APROBADO
    # La tarea solo cuenta lo aprobado.
    escenario["tarea"].refresh_from_db()
    assert escenario["tarea"].horas_ejecutadas == Decimal("4")

    _aprobar(segundo.registro)
    escenario["tarea"].refresh_from_db()
    assert escenario["tarea"].horas_ejecutadas == Decimal("6")


def test_dia_enviado_a_aprobacion_no_admite_cambios(escenario):
    primero, _ = _registrar(escenario, horas=4)
    services.enviar(primero.registro, escenario["usuario"])

    with pytest.raises(ErrorConflicto):
        _registrar(escenario, horas=1)
    assert RegistroTrabajo.objects.filter(tarea=escenario["tarea"]).count() == 1


def test_dia_rechazado_vuelve_a_borrador_al_agregar_tiempo(escenario):
    primero, _ = _registrar(escenario, horas=4)
    pmo = crear_usuario_con_rol("PMO")
    services.enviar(primero.registro, escenario["usuario"])
    services.rechazar(primero.registro, "Faltan detalles", pmo)

    segundo, _ = _registrar(escenario, horas=1)

    consolidado = segundo.registro
    assert consolidado.pk == primero.registro_id
    assert consolidado.estado_aprobacion == EstadoAprobacion.BORRADOR
    assert consolidado.motivo_rechazo == ""
    assert consolidado.horas == Decimal("5")


# --- editar y eliminar ---------------------------------------------------------


def test_actualizar_horas_recalcula_el_consolidado(escenario):
    primero, _ = _registrar(escenario, horas=2)
    _registrar(escenario, horas=1)

    cambiado, _ = trabajo.actualizar_trabajo(
        primero, escenario["usuario"], horas=5, comentario="Corregido"
    )

    assert cambiado.horas == Decimal("5")
    cambiado.registro.refresh_from_db()
    assert cambiado.registro.horas == Decimal("6")


def test_eliminar_un_trabajo_resta_y_el_ultimo_elimina_el_consolidado(escenario):
    primero, _ = _registrar(escenario, horas=2)
    segundo, _ = _registrar(escenario, horas=1)
    consolidado = primero.registro

    trabajo.eliminar_trabajo(primero, escenario["usuario"])
    consolidado.refresh_from_db()
    assert consolidado.horas == Decimal("1")

    trabajo.eliminar_trabajo(segundo, escenario["usuario"])
    assert not RegistroEjecucion.objects.filter(pk=consolidado.pk).exists()


def test_no_se_edita_ni_se_elimina_tiempo_aprobado_o_enviado(escenario):
    aprobado, _ = _registrar(escenario, horas=2)
    _aprobar(aprobado.registro)
    with pytest.raises(ErrorConflicto):
        trabajo.actualizar_trabajo(aprobado, escenario["usuario"], horas=1)
    with pytest.raises(ErrorConflicto):
        trabajo.eliminar_trabajo(aprobado, escenario["usuario"])

    enviado, _ = _registrar(escenario, horas=1, fecha=DIA + datetime.timedelta(days=1))
    services.enviar(enviado.registro, escenario["usuario"])
    with pytest.raises(ErrorConflicto):
        trabajo.eliminar_trabajo(enviado, escenario["usuario"])


# --- validaciones y advertencias -----------------------------------------------


@pytest.mark.parametrize("horas", [0, -1, 25])
def test_horas_fuera_de_rango_se_rechazan(escenario, horas):
    with pytest.raises(ValidationError):
        _registrar(escenario, horas=horas)


def test_no_se_registra_en_fecha_futura(escenario):
    manana = datetime.date.today() + datetime.timedelta(days=1)
    with pytest.raises(ValidationError):
        _registrar(escenario, fecha=manana)


def test_no_se_registra_en_tarea_cancelada_ni_proyecto_cerrado(escenario):
    escenario["tarea"].estado = EstadoTarea.CANCELADA
    escenario["tarea"].save()
    with pytest.raises(ValidationError):
        _registrar(escenario)

    escenario["tarea"].estado = EstadoTarea.PENDIENTE
    escenario["tarea"].save()
    escenario["proyecto"].estado = EstadoProyecto.CERRADO
    escenario["proyecto"].save()
    with pytest.raises(ValidationError):
        _registrar(escenario)


def test_no_se_registra_fuera_de_las_fechas_del_proyecto(escenario):
    with pytest.raises(ValidationError):
        _registrar(escenario, fecha=datetime.date(2025, 6, 1))


def test_un_registro_manual_que_cubre_el_dia_bloquea(escenario):
    RegistroEjecucionFactory(
        proyecto=escenario["proyecto"],
        recurso=escenario["recurso"],
        periodicidad="SEMANAL",
        periodo_inicio=DIA,
        periodo_fin=DIA + datetime.timedelta(days=6),
        horas=30,
        origen=OrigenRegistro.MANUAL,
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    with pytest.raises(ErrorReglaNegocio):
        _registrar(escenario)


def test_horas_de_jira_del_mismo_dia_solo_advierten(escenario):
    RegistroEjecucionFactory(
        proyecto=escenario["proyecto"],
        recurso=escenario["recurso"],
        periodicidad="DIARIA",
        periodo_inicio=DIA,
        periodo_fin=DIA,
        horas=3,
        origen=OrigenRegistro.JIRA,
        estado_aprobacion=EstadoAprobacion.APROBADO,
    )
    _, avisos = _registrar(escenario)
    assert any("Jira" in aviso for aviso in avisos)


def test_superar_lo_estimado_advierte_pero_no_bloquea(escenario):
    escenario["tarea"].horas_estimadas = 3
    escenario["tarea"].save()
    _, avisos = _registrar(escenario, horas=5)
    assert any("superan lo estimado" in aviso for aviso in avisos)


def test_horas_restantes_actualiza_la_tarea(escenario):
    _registrar(escenario, horas_restantes=6.5)
    escenario["tarea"].refresh_from_db()
    assert escenario["tarea"].horas_restantes == Decimal("6.5")
    with pytest.raises(ValidationError):
        _registrar(escenario, horas_restantes=-1)


# --- envío y reapertura --------------------------------------------------------


def test_enviar_pendientes_solo_envia_lo_abierto_del_tablero_en_el_rango(escenario):
    dentro, _ = _registrar(escenario, fecha=DIA)
    fuera, _ = _registrar(escenario, fecha=DIA + datetime.timedelta(days=20))

    enviados = trabajo.enviar_pendientes(
        escenario["recurso"],
        escenario["usuario"],
        desde=DIA,
        hasta=DIA + datetime.timedelta(days=6),
    )

    assert [r.pk for r in enviados] == [dentro.registro_id]
    dentro.registro.refresh_from_db()
    fuera.registro.refresh_from_db()
    assert dentro.registro.estado_aprobacion == EstadoAprobacion.ENVIADO
    assert fuera.registro.estado_aprobacion == EstadoAprobacion.BORRADOR


def test_no_se_reabre_un_dia_aprobado_si_hay_otro_registro_abierto(escenario):
    primero, _ = _registrar(escenario, horas=4)
    _aprobar(primero.registro)
    _registrar(escenario, horas=1)  # queda abierto

    with pytest.raises(ErrorConflicto):
        services.reabrir(primero.registro, crear_usuario_con_rol("PMO"))


# --- API -----------------------------------------------------------------------


def _datos(esc, **extra):
    datos = {"tarea": str(esc["tarea"].id), "fecha": str(DIA), "horas": "2.50"}
    datos.update(extra)
    return datos


def test_api_recurso_registra_su_tiempo(escenario, cliente):
    cliente.force_authenticate(user=escenario["usuario"])
    respuesta = cliente.post("/api/v1/registros-trabajo/", _datos(escenario), format="json")

    assert respuesta.status_code == 201, respuesta.content
    assert respuesta.data["horas"] == "2.50"
    assert respuesta.data["estado_aprobacion"] == "BORRADOR"
    assert respuesta.data["editable"] is True
    assert respuesta.data["advertencias"] == []
    assert str(respuesta.data["recurso"]) == str(escenario["recurso"].id)


def test_api_recurso_no_registra_en_tarea_ajena_ni_a_nombre_de_otro(escenario, cliente):
    ajena = TareaFactory(proyecto=escenario["proyecto"], responsable=RecursoFactory())
    cliente.force_authenticate(user=escenario["usuario"])

    respuesta = cliente.post(
        "/api/v1/registros-trabajo/", _datos(escenario, tarea=str(ajena.id)), format="json"
    )
    assert respuesta.status_code == 403

    otro = RecursoFactory()
    respuesta = cliente.post(
        "/api/v1/registros-trabajo/", _datos(escenario, recurso=str(otro.id)), format="json"
    )
    assert respuesta.status_code == 403


def test_api_lider_del_proyecto_registra_a_nombre_del_recurso(escenario, cliente):
    cliente.force_authenticate(user=escenario["lider"])
    respuesta = cliente.post(
        "/api/v1/registros-trabajo/",
        _datos(escenario, recurso=str(escenario["recurso"].id)),
        format="json",
    )
    assert respuesta.status_code == 201, respuesta.content
    assert str(respuesta.data["recurso"]) == str(escenario["recurso"].id)


def test_api_lider_de_otro_proyecto_no_registra(escenario, cliente):
    ajeno = crear_usuario_con_rol("LIDER")
    cliente.force_authenticate(user=ajeno)
    respuesta = cliente.post(
        "/api/v1/registros-trabajo/",
        _datos(escenario, recurso=str(escenario["recurso"].id)),
        format="json",
    )
    assert respuesta.status_code == 403


def test_api_consulta_no_escribe(escenario, cliente):
    cliente.force_authenticate(user=crear_usuario_con_rol("CONSULTA"))
    respuesta = cliente.post("/api/v1/registros-trabajo/", _datos(escenario), format="json")
    assert respuesta.status_code == 403


def test_api_el_recurso_solo_ve_su_propio_tiempo(escenario, cliente):
    _registrar(escenario)
    otro_usuario = crear_usuario_con_rol("RECURSO")
    otro = RecursoFactory(usuario=otro_usuario)
    AsignacionRecursoFactory(proyecto=escenario["proyecto"], recurso=otro)
    cliente.force_authenticate(user=otro_usuario)
    assert cliente.get("/api/v1/registros-trabajo/").data["count"] == 0

    cliente.force_authenticate(user=escenario["usuario"])
    assert cliente.get("/api/v1/registros-trabajo/").data["count"] == 1
    cliente.force_authenticate(user=escenario["lider"])
    assert cliente.get("/api/v1/registros-trabajo/").data["count"] == 1


def test_api_modifica_y_elimina_mientras_esta_abierto(escenario, cliente):
    registro_trabajo, _ = _registrar(escenario, horas=2)
    cliente.force_authenticate(user=escenario["usuario"])
    url = f"/api/v1/registros-trabajo/{registro_trabajo.id}/"

    respuesta = cliente.patch(url, {"horas": "4", "comentario": "Ajuste"}, format="json")
    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.data["horas"] == "4.00"

    assert cliente.delete(url).status_code == 204
    assert not RegistroEjecucion.objects.filter(tarea=escenario["tarea"]).exists()


def test_api_no_modifica_tiempo_enviado(escenario, cliente):
    registro_trabajo, _ = _registrar(escenario, horas=2)
    services.enviar(registro_trabajo.registro, escenario["usuario"])
    cliente.force_authenticate(user=escenario["usuario"])

    respuesta = cliente.patch(
        f"/api/v1/registros-trabajo/{registro_trabajo.id}/", {"horas": "1"}, format="json"
    )
    assert respuesta.status_code == 409


def test_api_otro_recurso_no_modifica_tiempo_ajeno(escenario, cliente):
    registro_trabajo, _ = _registrar(escenario, horas=2)
    otro_usuario = crear_usuario_con_rol("RECURSO")
    RecursoFactory(usuario=otro_usuario)
    cliente.force_authenticate(user=otro_usuario)

    respuesta = cliente.patch(
        f"/api/v1/registros-trabajo/{registro_trabajo.id}/", {"horas": "1"}, format="json"
    )
    assert respuesta.status_code in (403, 404)


def test_api_enviar_manda_a_aprobacion_el_tiempo_abierto(escenario, cliente):
    _registrar(escenario, horas=2)
    cliente.force_authenticate(user=escenario["usuario"])

    respuesta = cliente.post(
        "/api/v1/registros-trabajo/enviar/", {"desde": str(DIA), "hasta": str(DIA)}, format="json"
    )
    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.data["enviados"] == 1
    assert (
        RegistroEjecucion.objects.get(tarea=escenario["tarea"]).estado_aprobacion
        == EstadoAprobacion.ENVIADO
    )


def test_api_el_consolidado_del_tablero_no_se_edita_directamente(escenario, cliente):
    registro_trabajo, _ = _registrar(escenario, horas=2)
    cliente.force_authenticate(user=escenario["usuario"])

    respuesta = cliente.patch(
        f"/api/v1/registros-ejecucion/{registro_trabajo.registro_id}/",
        {"horas": "9"},
        format="json",
    )
    assert respuesta.status_code == 409
