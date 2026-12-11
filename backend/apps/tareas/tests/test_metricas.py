"""Métricas del tablero: burndown, velocidad, flujo acumulado y tiempo de ciclo (fase 9)."""

import datetime

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.choices import EstadoSprint, EstadoTarea, OrigenSprint, TipoEvento, TipoTablero
from apps.expediente.models import EntradaBitacora
from apps.proyectos.tests.factories import ProyectoFactory
from apps.recursos.tests.factories import AsignacionRecursoFactory, RecursoFactory
from apps.tareas import metricas
from apps.tareas.models import Sprint, Tarea
from apps.tareas.tests.factories import TareaFactory
from conftest import crear_usuario_con_rol

pytestmark = pytest.mark.django_db

D = datetime.date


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
    AsignacionRecursoFactory(proyecto=proyecto, recurso=RecursoFactory(usuario=usuario))
    return {
        "lider": lider,
        "proyecto": proyecto,
        "usuario": usuario,
        "otro_lider": crear_usuario_con_rol("LIDER"),
    }


def _momento(dia: datetime.date) -> datetime.datetime:
    return timezone.make_aware(datetime.datetime(dia.year, dia.month, dia.day, 12, 0))


def _sprint(proyecto, **datos):
    base = {"nombre": "Sprint", "estado": EstadoSprint.ACTIVO, "origen": OrigenSprint.APLICACION}
    return Sprint.objects.create(proyecto=proyecto, **{**base, **datos})


def _tarea(proyecto, creada=None, **datos):
    tarea = TareaFactory(proyecto=proyecto, **datos)
    if creada:
        Tarea.objects.filter(pk=tarea.pk).update(creado_en=_momento(creada))
        tarea.refresh_from_db()
    return tarea


def _cambio(tarea, dia, antes, despues):
    evento = EntradaBitacora.objects.create(
        proyecto=tarea.proyecto,
        tipo_evento=TipoEvento.CAMBIO_ESTADO,
        entidad="Tarea",
        entidad_id=tarea.id,
        descripcion="Cambio de estado",
        datos_antes={"estado": antes},
        datos_despues={"estado": despues},
    )
    EntradaBitacora.objects.filter(pk=evento.pk).update(ocurrido_en=_momento(dia))


def _visibles(proyecto):
    return Tarea.objects.filter(proyecto=proyecto, activo=True)


# --- burndown -----------------------------------------------------------------------


def test_el_burndown_resta_las_horas_el_dia_que_se_completa_cada_tarea(esc):
    proyecto = esc["proyecto"]
    sprint = _sprint(
        proyecto,
        fecha_inicio=D(2026, 3, 2),
        fecha_fin=D(2026, 3, 13),
        horas_comprometidas=20,
    )
    _tarea(proyecto, sprint=sprint, horas_estimadas=10, estado=EstadoTarea.PENDIENTE)
    _tarea(
        proyecto,
        sprint=sprint,
        horas_estimadas=10,
        estado=EstadoTarea.COMPLETADA,
        fecha_fin_real=D(2026, 3, 5),
    )

    datos = metricas.burndown(sprint, _visibles(proyecto), hoy=D(2026, 3, 9))
    por_dia = {d["fecha"]: d for d in datos["dias"]}

    assert len(datos["dias"]) == 12
    assert datos["horas_comprometidas"] == 20
    assert datos["horas_completadas"] == 10
    assert por_dia["2026-03-04"]["restantes"] == 20
    assert por_dia["2026-03-05"]["restantes"] == 10
    assert por_dia["2026-03-09"]["restantes"] == 10
    assert por_dia["2026-03-10"]["restantes"] is None  # aún no llega ese día


def test_la_linea_ideal_baja_solo_en_dias_habiles(esc):
    proyecto = esc["proyecto"]
    sprint = _sprint(
        proyecto, fecha_inicio=D(2026, 3, 2), fecha_fin=D(2026, 3, 13), horas_comprometidas=20
    )

    por_dia = {
        d["fecha"]: d["ideal"] for d in metricas.burndown(sprint, _visibles(proyecto))["dias"]
    }

    assert por_dia["2026-03-02"] == 18  # 1 de 10 días hábiles
    assert por_dia["2026-03-06"] == 10  # viernes: 5 de 10
    assert por_dia["2026-03-07"] == 10  # el fin de semana no baja
    assert por_dia["2026-03-08"] == 10
    assert por_dia["2026-03-13"] == 0


def test_un_sprint_sin_fechas_devuelve_el_burndown_vacio(esc):
    proyecto = esc["proyecto"]
    sprint = _sprint(proyecto, estado=EstadoSprint.FUTURO)
    _tarea(proyecto, sprint=sprint, horas_estimadas=6)

    datos = metricas.burndown(sprint, _visibles(proyecto))

    assert datos["dias"] == []
    assert datos["horas_comprometidas"] == 6  # sin comprometidas, la suma actual


def test_el_burndown_avisa_cuando_el_alcance_crecio(esc):
    proyecto = esc["proyecto"]
    sprint = _sprint(
        proyecto, fecha_inicio=D(2026, 3, 2), fecha_fin=D(2026, 3, 6), horas_comprometidas=10
    )
    _tarea(proyecto, sprint=sprint, horas_estimadas=10)
    _tarea(proyecto, sprint=sprint, horas_estimadas=5)

    datos = metricas.burndown(sprint, _visibles(proyecto))

    assert datos["horas_comprometidas"] == 10
    assert datos["alcance_actual"] == 15


# --- velocidad ----------------------------------------------------------------------


def test_la_velocidad_cuenta_las_horas_completadas_de_cada_sprint_cerrado(esc):
    proyecto = esc["proyecto"]
    s1 = _sprint(
        proyecto,
        nombre="S1",
        estado=EstadoSprint.CERRADO,
        fecha_cierre=D(2026, 2, 13),
        horas_comprometidas=30,
    )
    s2 = _sprint(
        proyecto,
        nombre="S2",
        estado=EstadoSprint.CERRADO,
        fecha_cierre=D(2026, 2, 27),
        horas_comprometidas=20,
    )
    activo = _sprint(proyecto, nombre="S3", horas_comprometidas=12)
    for sprint, horas, estado in [
        (s1, 10, EstadoTarea.COMPLETADA),
        (s1, 20, EstadoTarea.COMPLETADA),
        (s2, 8, EstadoTarea.COMPLETADA),
        (s2, 4, EstadoTarea.PENDIENTE),
        (activo, 6, EstadoTarea.COMPLETADA),
    ]:
        _tarea(proyecto, sprint=sprint, horas_estimadas=horas, estado=estado)

    datos = metricas.velocidad(proyecto, _visibles(proyecto))

    assert [s["nombre"] for s in datos["sprints"]] == ["S1", "S2"]
    assert [s["completadas"] for s in datos["sprints"]] == [30, 8]
    assert datos["sprints"][1]["tareas"] == 2
    assert datos["sprints"][1]["tareas_completadas"] == 1
    assert datos["promedio"] == 19
    assert datos["en_curso"]["nombre"] == "S3"
    assert datos["en_curso"]["completadas"] == 6


def test_la_velocidad_sin_sprints_cerrados_no_tiene_promedio(esc):
    datos = metricas.velocidad(esc["proyecto"], _visibles(esc["proyecto"]))

    assert datos == {"sprints": [], "en_curso": None, "promedio": None}


def test_la_velocidad_muestra_solo_los_ultimos_seis_sprints(esc):
    proyecto = esc["proyecto"]
    for n in range(8):
        _sprint(
            proyecto,
            nombre=f"S{n}",
            estado=EstadoSprint.CERRADO,
            fecha_cierre=D(2026, 1, 1) + datetime.timedelta(days=14 * n),
        )

    nombres = [s["nombre"] for s in metricas.velocidad(proyecto, _visibles(proyecto))["sprints"]]

    assert nombres == ["S2", "S3", "S4", "S5", "S6", "S7"]


# --- flujo acumulado ------------------------------------------------------------------


def _tarea_con_historia(proyecto):
    tarea = _tarea(
        proyecto,
        creada=D(2026, 3, 1),
        estado=EstadoTarea.COMPLETADA,
        fecha_fin_real=D(2026, 3, 6),
    )
    _cambio(tarea, D(2026, 3, 3), "PENDIENTE", "EN_PROGRESO")
    _cambio(tarea, D(2026, 3, 6), "EN_PROGRESO", "COMPLETADA")
    return tarea


def test_el_flujo_acumulado_reconstruye_el_estado_de_cada_dia(esc):
    proyecto = esc["proyecto"]
    _tarea_con_historia(proyecto)

    datos = metricas.flujo_acumulado(proyecto, _visibles(proyecto), 8, hoy=D(2026, 3, 8))
    estado_por_dia = {
        d["fecha"]: next(e for e, n in d["conteos"].items() if n)
        for d in datos["dias"]
        if any(d["conteos"].values())
    }

    assert len(datos["dias"]) == 8
    assert estado_por_dia["2026-03-01"] == "PENDIENTE"
    assert estado_por_dia["2026-03-02"] == "PENDIENTE"
    assert estado_por_dia["2026-03-03"] == "EN_PROGRESO"
    assert estado_por_dia["2026-03-05"] == "EN_PROGRESO"
    assert estado_por_dia["2026-03-06"] == "COMPLETADA"
    assert estado_por_dia["2026-03-08"] == "COMPLETADA"
    assert datos["sin_historial"] == 0


def test_una_tarea_aun_no_creada_no_cuenta_y_sin_eventos_usa_su_estado_actual(esc):
    proyecto = esc["proyecto"]
    _tarea(proyecto, creada=D(2026, 3, 5), estado=EstadoTarea.EN_PROGRESO)

    datos = metricas.flujo_acumulado(proyecto, _visibles(proyecto), 7, hoy=D(2026, 3, 8))
    por_dia = {d["fecha"]: sum(d["conteos"].values()) for d in datos["dias"]}

    assert por_dia["2026-03-04"] == 0
    assert por_dia["2026-03-05"] == 1
    assert datos["dias"][-1]["conteos"]["EN_PROGRESO"] == 1
    assert datos["sin_historial"] == 1


def test_el_flujo_acumulado_ignora_las_tareas_con_subtareas(esc):
    proyecto = esc["proyecto"]
    padre = _tarea(proyecto, creada=D(2026, 3, 1))
    _tarea(proyecto, creada=D(2026, 3, 1), tarea_padre=padre)

    datos = metricas.flujo_acumulado(proyecto, _visibles(proyecto), 7, hoy=D(2026, 3, 8))

    assert datos["tareas"] == 1


# --- tiempo de ciclo --------------------------------------------------------------------


def test_el_tiempo_de_ciclo_va_de_en_progreso_a_completada(esc):
    proyecto = esc["proyecto"]
    tarea = _tarea_con_historia(proyecto)

    datos = metricas.tiempo_ciclo(proyecto, _visibles(proyecto), 30, hoy=D(2026, 3, 10))

    assert datos["con_ciclo"] == 1
    assert datos["promedio"] == 3
    assert datos["mediana"] == 3
    assert datos["maximo"] == 3
    assert datos["recientes"][0]["codigo"] == tarea.codigo
    assert datos["recientes"][0]["dias"] == 3
    tiempos = {t["estado"]: t["promedio_dias"] for t in datos["tiempo_en_estado"]}
    assert tiempos == {"PENDIENTE": 2, "EN_PROGRESO": 3}


def test_el_ciclo_usa_la_fecha_de_inicio_real_si_no_hay_historial(esc):
    proyecto = esc["proyecto"]
    _tarea(
        proyecto,
        creada=D(2026, 3, 1),
        estado=EstadoTarea.COMPLETADA,
        fecha_inicio_real=D(2026, 3, 2),
        fecha_fin_real=D(2026, 3, 6),
    )
    _tarea(
        proyecto,
        creada=D(2026, 3, 1),
        estado=EstadoTarea.COMPLETADA,
        fecha_inicio_real=None,
        fecha_fin_real=D(2026, 3, 6),
    )

    datos = metricas.tiempo_ciclo(proyecto, _visibles(proyecto), 30, hoy=D(2026, 3, 10))

    assert datos["tareas"] == 2
    assert datos["con_ciclo"] == 1
    assert datos["sin_dato"] == 1
    assert datos["promedio"] == 4
    assert datos["tiempo_en_estado"] == []  # sin eventos no se puede medir el tiempo por estado


def test_el_ciclo_solo_cuenta_lo_completado_dentro_de_la_ventana(esc):
    proyecto = esc["proyecto"]
    _tarea(
        proyecto,
        creada=D(2026, 1, 1),
        estado=EstadoTarea.COMPLETADA,
        fecha_inicio_real=D(2026, 1, 2),
        fecha_fin_real=D(2026, 1, 20),
    )

    datos = metricas.tiempo_ciclo(proyecto, _visibles(proyecto), 30, hoy=D(2026, 3, 10))

    assert datos["tareas"] == 0
    assert datos["promedio"] is None
    assert datos["mediana"] is None


def test_la_ventana_de_dias_se_acota():
    assert metricas.acotar_dias("30", 90) == 30
    assert metricas.acotar_dias("1", 90) == 7
    assert metricas.acotar_dias("9999", 90) == 180
    assert metricas.acotar_dias("abc", 90) == 90
    assert metricas.acotar_dias(None, 30) == 30


# --- API ------------------------------------------------------------------------------------


def test_los_endpoints_de_metricas_responden_al_lider(esc, cliente):
    proyecto = esc["proyecto"]
    sprint = _sprint(proyecto, fecha_inicio=D(2026, 3, 2), fecha_fin=D(2026, 3, 13))
    _tarea(proyecto, sprint=sprint, horas_estimadas=4)
    cliente.force_authenticate(user=esc["lider"])
    base = f"/api/v1/proyectos/{proyecto.id}"

    assert cliente.get(f"/api/v1/sprints/{sprint.id}/burndown/").status_code == 200
    assert cliente.get(f"{base}/velocidad/").status_code == 200
    flujo = cliente.get(f"{base}/flujo-acumulado/?dias=10")
    assert flujo.status_code == 200
    assert len(flujo.data["dias"]) == 10
    assert cliente.get(f"{base}/tiempo-ciclo/").status_code == 200


def test_un_lider_ajeno_no_ve_las_metricas_y_un_sprint_inexistente_da_404(esc, cliente):
    proyecto = esc["proyecto"]
    sprint = _sprint(proyecto)
    cliente.force_authenticate(user=esc["otro_lider"])

    assert cliente.get(f"/api/v1/sprints/{sprint.id}/burndown/").status_code == 404
    assert cliente.get(f"/api/v1/proyectos/{proyecto.id}/velocidad/").status_code == 404
    assert cliente.get(f"/api/v1/proyectos/{proyecto.id}/flujo-acumulado/").status_code == 404
    assert cliente.get(f"/api/v1/proyectos/{proyecto.id}/tiempo-ciclo/").status_code == 404

    cliente.force_authenticate(user=esc["lider"])
    inexistente = "00000000-0000-0000-0000-000000000000"
    assert cliente.get(f"/api/v1/sprints/{inexistente}/burndown/").status_code == 404


def test_un_recurso_ve_las_metricas_de_sus_proyectos_y_no_las_de_otros(esc, cliente):
    proyecto = esc["proyecto"]
    _tarea(proyecto, estado=EstadoTarea.PENDIENTE)
    _tarea(proyecto, estado=EstadoTarea.PENDIENTE)
    ajeno = crear_usuario_con_rol("RECURSO")
    RecursoFactory(usuario=ajeno)
    url = f"/api/v1/proyectos/{proyecto.id}/flujo-acumulado/"

    cliente.force_authenticate(user=esc["usuario"])
    respuesta = cliente.get(url)
    assert respuesta.status_code == 200
    assert respuesta.data["tareas"] == 2

    cliente.force_authenticate(user=ajeno)
    assert cliente.get(url).status_code == 404
