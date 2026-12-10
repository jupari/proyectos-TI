"""API del tablero ágil (fase 17): configuración, tarjetas por columna y mover tarjetas."""

import datetime

import pytest
from rest_framework.test import APIClient

from apps.core.choices import EstadoSprint, EstadoTarea, TipoTablero
from apps.proyectos.tests.factories import ProyectoFactory
from apps.recursos.tests.factories import AsignacionRecursoFactory, RecursoFactory
from apps.tareas.models import Sprint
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
    usuario = crear_usuario_con_rol("RECURSO")
    recurso = RecursoFactory(usuario=usuario)
    AsignacionRecursoFactory(proyecto=proyecto, recurso=recurso)
    return {"lider": lider, "proyecto": proyecto, "usuario": usuario, "recurso": recurso}


def _url(esc, sufijo=""):
    return f"/api/v1/proyectos/{esc['proyecto'].id}/tablero/{sufijo}"


def _columna(esc, estado):
    return esc["proyecto"].tablero.columnas.filter(activo=True, estado=estado).first()


def _ids(columnas, estado):
    return [t["id"] for c in columnas if c["estado"] == estado for t in c["tarjetas"]]


# --- configuración -------------------------------------------------------------


def test_get_devuelve_la_configuracion_con_las_columnas_por_defecto(esc, cliente):
    cliente.force_authenticate(user=esc["lider"])
    respuesta = cliente.get(_url(esc))

    assert respuesta.status_code == 200
    assert respuesta.data["tipo"] == "KANBAN"
    assert respuesta.data["sincronizado_jira"] is False
    assert respuesta.data["sprint_activo"] is None
    assert [c["estado"] for c in respuesta.data["columnas"]] == [
        "PENDIENTE", "EN_PROGRESO", "EN_REVISION", "BLOQUEADA", "COMPLETADA", "CANCELADA",
    ]


def test_quien_no_ve_el_proyecto_recibe_404(esc, cliente):
    ajeno = crear_usuario_con_rol("RECURSO")
    RecursoFactory(usuario=ajeno)
    cliente.force_authenticate(user=ajeno)
    assert cliente.get(_url(esc)).status_code == 404


def test_solo_pmo_o_gerente_configuran_el_tablero(esc, cliente):
    cuerpo = {"tipo": "SCRUM", "duracion_sprint_dias": 7, "horas_por_jornada": "6"}

    cliente.force_authenticate(user=esc["usuario"])
    assert cliente.put(_url(esc), cuerpo, format="json").status_code == 403

    cliente.force_authenticate(user=esc["lider"])
    respuesta = cliente.put(_url(esc), cuerpo, format="json")
    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.data["tipo"] == TipoTablero.SCRUM
    assert respuesta.data["duracion_sprint_dias"] == 7
    assert respuesta.data["horas_por_jornada"] == "6.00"

    cliente.force_authenticate(user=crear_usuario_con_rol("PMO"))
    assert cliente.put(_url(esc), {"tipo": "KANBAN"}, format="json").status_code == 200

    cliente.force_authenticate(user=crear_usuario_con_rol("LIDER"))
    assert cliente.put(_url(esc), {"tipo": "KANBAN"}, format="json").status_code in (403, 404)


def test_reemplazar_columnas_renombra_agrega_y_quita(esc, cliente):
    cliente.force_authenticate(user=esc["lider"])
    actuales = cliente.get(_url(esc)).data["columnas"]
    por_estado = {c["estado"]: c for c in actuales}

    nuevas = [
        {"id": por_estado["PENDIENTE"]["id"], "nombre": "Backlog", "estado": "PENDIENTE"},
        {"id": por_estado["EN_PROGRESO"]["id"], "nombre": "Desarrollo", "estado": "EN_PROGRESO",
         "limite_wip": 3},
        {"nombre": "QA", "estado": "EN_REVISION"},
        {"id": por_estado["COMPLETADA"]["id"], "nombre": "Hecho", "estado": "COMPLETADA"},
    ]
    respuesta = cliente.put(_url(esc), {"columnas": nuevas}, format="json")

    assert respuesta.status_code == 200, respuesta.content
    columnas = respuesta.data["columnas"]
    assert [(c["nombre"], c["orden"]) for c in columnas] == [
        ("Backlog", 1), ("Desarrollo", 2), ("QA", 3), ("Hecho", 4),
    ]
    assert columnas[1]["limite_wip"] == 3
    assert columnas[0]["id"] == por_estado["PENDIENTE"]["id"]  # se conservó, no se recreó


@pytest.mark.parametrize(
    "columnas",
    [
        [],
        [{"nombre": "A", "estado": "PENDIENTE"}, {"nombre": "a", "estado": "EN_PROGRESO"},
         {"nombre": "C", "estado": "COMPLETADA"}],
        [{"nombre": "A", "estado": "PENDIENTE"}, {"nombre": "B", "estado": "EN_PROGRESO"}],
    ],
)
def test_columnas_invalidas_se_rechazan(esc, cliente, columnas):
    cliente.force_authenticate(user=esc["lider"])
    respuesta = cliente.put(_url(esc), {"columnas": columnas}, format="json")
    assert respuesta.status_code == 400


def test_quitar_una_columna_no_hace_desaparecer_sus_tareas(esc, cliente):
    tarea = TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.EN_REVISION)
    cliente.force_authenticate(user=esc["lider"])
    por_estado = {c["estado"]: c for c in cliente.get(_url(esc)).data["columnas"]}
    sin_revision = [
        {"id": c["id"], "nombre": c["nombre"], "estado": c["estado"]}
        for estado, c in por_estado.items()
        if estado in ("PENDIENTE", "EN_PROGRESO", "COMPLETADA")
    ]
    assert cliente.put(_url(esc), {"columnas": sin_revision}, format="json").status_code == 200

    datos = cliente.get(_url(esc, "tarjetas/")).data
    assert [t["id"] for t in datos["sin_columna"]] == [str(tarea.id)]


# --- tarjetas -----------------------------------------------------------------


def test_tarjetas_agrupadas_por_columna_y_solo_hojas(esc, cliente):
    padre = TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.EN_PROGRESO)
    hija = TareaFactory(proyecto=esc["proyecto"], tarea_padre=padre, estado=EstadoTarea.PENDIENTE)
    suelta = TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.COMPLETADA)
    cliente.force_authenticate(user=esc["lider"])

    datos = cliente.get(_url(esc, "tarjetas/")).data

    assert _ids(datos["columnas"], "PENDIENTE") == [str(hija.id)]
    assert _ids(datos["columnas"], "COMPLETADA") == [str(suelta.id)]
    assert _ids(datos["columnas"], "EN_PROGRESO") == []  # el padre se muestra como contexto
    tarjeta = datos["columnas"][0]["tarjetas"][0]
    assert tarjeta["padre"]["codigo"] == padre.codigo
    assert tarjeta["bloqueada_por_jira"] is False


def test_tarjetas_informan_el_recurso_del_usuario(esc, cliente):
    cliente.force_authenticate(user=esc["usuario"])
    propio = cliente.get(_url(esc, "tarjetas/")).data["mi_recurso"]
    assert propio == {"id": str(esc["recurso"].id), "nombre": esc["recurso"].nombre}

    cliente.force_authenticate(user=esc["lider"])
    assert cliente.get(_url(esc, "tarjetas/")).data["mi_recurso"] is None


def test_tarjeta_vencida_y_columna_que_excede_el_wip(esc, cliente):
    ayer = datetime.date.today() - datetime.timedelta(days=1)
    TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.EN_PROGRESO, fecha_fin_plan=ayer)
    proxima = datetime.date.today() + datetime.timedelta(days=10)
    TareaFactory(
        proyecto=esc["proyecto"], estado=EstadoTarea.EN_PROGRESO, fecha_fin_plan=proxima
    )
    columna = _columna(esc, EstadoTarea.EN_PROGRESO)
    columna.limite_wip = 1
    columna.save()
    cliente.force_authenticate(user=esc["lider"])

    datos = cliente.get(_url(esc, "tarjetas/")).data
    en_curso = next(c for c in datos["columnas"] if c["estado"] == "EN_PROGRESO")

    assert en_curso["total"] == 2
    assert en_curso["excede_wip"] is True
    assert sum(1 for t in en_curso["tarjetas"] if t["vencida"]) == 1


def test_filtros_rapidos(esc, cliente):
    mia = TareaFactory(proyecto=esc["proyecto"], responsable=esc["recurso"], nombre="Pantalla")
    TareaFactory(proyecto=esc["proyecto"], nombre="Otra cosa", epica_clave="EP-1", tipo="CAMBIO")
    cliente.force_authenticate(user=esc["lider"])

    por = lambda **p: [  # noqa: E731
        t["id"]
        for c in cliente.get(_url(esc, "tarjetas/"), p).data["columnas"]
        for t in c["tarjetas"]
    ]
    assert len(por()) == 2
    assert por(responsable=str(esc["recurso"].id)) == [str(mia.id)]
    assert len(por(epica="EP-1")) == 1
    assert len(por(tipo="CAMBIO")) == 1
    assert por(q="pantalla") == [str(mia.id)]

    cliente.force_authenticate(user=esc["usuario"])
    assert por(mis_tareas="true") == [str(mia.id)]


def test_scrum_muestra_solo_el_sprint_activo_y_se_puede_pedir_otro(esc, cliente):
    tablero = esc["proyecto"].tablero
    tablero.tipo = TipoTablero.SCRUM
    tablero.save()
    activo = Sprint.objects.create(
        proyecto=esc["proyecto"], nombre="Sprint 1", origen="APLICACION", estado=EstadoSprint.ACTIVO
    )
    futuro = Sprint.objects.create(
        proyecto=esc["proyecto"], nombre="Sprint 2", origen="APLICACION", estado=EstadoSprint.FUTURO
    )
    en_activo = TareaFactory(proyecto=esc["proyecto"], sprint=activo)
    en_futuro = TareaFactory(proyecto=esc["proyecto"], sprint=futuro)
    backlog = TareaFactory(proyecto=esc["proyecto"])
    cliente.force_authenticate(user=esc["lider"])

    def ids(**p):
        datos = cliente.get(_url(esc, "tarjetas/"), p).data
        return {t["id"] for c in datos["columnas"] for t in c["tarjetas"]}

    assert ids() == {str(en_activo.id)}
    assert ids(sprint="backlog") == {str(backlog.id)}
    assert ids(sprint=str(futuro.id)) == {str(en_futuro.id)}
    assert len(ids(sprint="todos")) == 3
    assert cliente.get(_url(esc)).data["sprint_activo"]["nombre"] == "Sprint 1"


def test_el_recurso_ve_las_tarjetas_de_sus_proyectos_pero_no_de_otros(esc, cliente):
    TareaFactory(proyecto=esc["proyecto"])
    otro = ProyectoFactory()
    TareaFactory(proyecto=otro)
    cliente.force_authenticate(user=esc["usuario"])

    assert cliente.get(_url(esc, "tarjetas/")).status_code == 200
    assert cliente.get(f"/api/v1/proyectos/{otro.id}/tablero/tarjetas/").status_code == 404


# --- mover --------------------------------------------------------------------


def _mover(cliente, tarea, columna, **extra):
    return cliente.post(
        f"/api/v1/tareas/{tarea.id}/mover/", {"columna": str(columna.id), **extra}, format="json"
    )


def test_mover_a_otra_columna_cambia_el_estado(esc, cliente):
    tarea = TareaFactory(proyecto=esc["proyecto"], responsable=esc["recurso"])
    cliente.force_authenticate(user=esc["usuario"])

    respuesta = _mover(cliente, tarea, _columna(esc, EstadoTarea.EN_PROGRESO))

    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.data["estado"] == "EN_PROGRESO"
    tarea.refresh_from_db()
    assert tarea.estado == EstadoTarea.EN_PROGRESO
    assert tarea.fecha_inicio_real is not None
    assert tarea.columna == _columna(esc, EstadoTarea.EN_PROGRESO)


def test_mover_entre_columnas_del_mismo_estado_solo_cambia_la_columna(esc, cliente):
    qa = esc["proyecto"].tablero.columnas.create(nombre="QA", orden=50, estado="EN_REVISION")
    tarea = TareaFactory(
        proyecto=esc["proyecto"], responsable=esc["recurso"], estado=EstadoTarea.EN_REVISION
    )
    cliente.force_authenticate(user=esc["usuario"])

    assert _mover(cliente, tarea, qa).status_code == 200
    tarea.refresh_from_db()
    assert tarea.estado == EstadoTarea.EN_REVISION and tarea.columna == qa

    datos = cliente.get(_url(esc, "tarjetas/")).data
    assert _ids([c for c in datos["columnas"] if c["id"] == str(qa.id)], "EN_REVISION") == [
        str(tarea.id)
    ]


def test_mover_a_bloqueada_exige_el_motivo(esc, cliente):
    tarea = TareaFactory(proyecto=esc["proyecto"], responsable=esc["recurso"])
    cliente.force_authenticate(user=esc["usuario"])
    columna = _columna(esc, EstadoTarea.BLOQUEADA)

    assert _mover(cliente, tarea, columna).status_code == 400
    respuesta = _mover(cliente, tarea, columna, nota="Espera al cliente")
    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.data["estado"] == "BLOQUEADA"


def test_el_limite_wip_bloquea_el_movimiento(esc, cliente):
    columna = _columna(esc, EstadoTarea.EN_PROGRESO)
    columna.limite_wip = 1
    columna.save()
    TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.EN_PROGRESO)
    tarea = TareaFactory(proyecto=esc["proyecto"], responsable=esc["recurso"])
    cliente.force_authenticate(user=esc["usuario"])

    respuesta = _mover(cliente, tarea, columna)

    assert respuesta.status_code == 422
    tarea.refresh_from_db()
    assert tarea.estado == EstadoTarea.PENDIENTE


def test_reordenar_dentro_de_la_misma_columna_no_aplica_el_wip(esc, cliente):
    columna = _columna(esc, EstadoTarea.EN_PROGRESO)
    columna.limite_wip = 2
    columna.save()
    a = TareaFactory(proyecto=esc["proyecto"], estado=EstadoTarea.EN_PROGRESO, orden_tablero=0)
    b = TareaFactory(
        proyecto=esc["proyecto"], estado=EstadoTarea.EN_PROGRESO, orden_tablero=1,
        responsable=esc["recurso"],
    )
    cliente.force_authenticate(user=esc["usuario"])

    assert _mover(cliente, b, columna, posicion=0).status_code == 200
    datos = cliente.get(_url(esc, "tarjetas/")).data
    assert _ids(datos["columnas"], "EN_PROGRESO") == [str(b.id), str(a.id)]


def test_la_posicion_ordena_las_tarjetas_de_la_columna(esc, cliente):
    columna = _columna(esc, EstadoTarea.PENDIENTE)
    uno = TareaFactory(proyecto=esc["proyecto"], orden_tablero=0)
    dos = TareaFactory(proyecto=esc["proyecto"], orden_tablero=1)
    tres = TareaFactory(proyecto=esc["proyecto"], orden_tablero=2, responsable=esc["recurso"])
    cliente.force_authenticate(user=esc["usuario"])

    assert _mover(cliente, tres, columna, posicion=1).status_code == 200

    datos = cliente.get(_url(esc, "tarjetas/")).data
    assert _ids(datos["columnas"], "PENDIENTE") == [str(uno.id), str(tres.id), str(dos.id)]


def test_las_tareas_de_jira_no_se_mueven_aqui(esc, cliente):
    tarea = TareaFactory(proyecto=esc["proyecto"], responsable=esc["recurso"], clave_jira="PDT-1")
    cliente.force_authenticate(user=esc["usuario"])

    assert _mover(cliente, tarea, _columna(esc, EstadoTarea.EN_PROGRESO)).status_code == 422
    datos = cliente.get(_url(esc, "tarjetas/")).data
    assert datos["columnas"][0]["tarjetas"][0]["bloqueada_por_jira"] is True


def test_una_tarjeta_desactualizada_devuelve_409(esc, cliente):
    tarea = TareaFactory(proyecto=esc["proyecto"], responsable=esc["recurso"])
    cliente.force_authenticate(user=esc["usuario"])
    leida = cliente.get(_url(esc, "tarjetas/")).data["columnas"][0]["tarjetas"][0]["actualizado_en"]

    assert _mover(cliente, tarea, _columna(esc, EstadoTarea.EN_PROGRESO)).status_code == 200
    respuesta = _mover(
        cliente, tarea, _columna(esc, EstadoTarea.EN_REVISION), actualizado_en=leida
    )
    assert respuesta.status_code == 409


def test_permisos_para_mover(esc, cliente):
    ajena = TareaFactory(proyecto=esc["proyecto"], responsable=RecursoFactory())
    columna = _columna(esc, EstadoTarea.EN_PROGRESO)

    cliente.force_authenticate(user=esc["usuario"])
    assert _mover(cliente, ajena, columna).status_code == 403

    cliente.force_authenticate(user=esc["lider"])
    assert _mover(cliente, ajena, columna).status_code == 200

    cliente.force_authenticate(user=crear_usuario_con_rol("CONSULTA"))
    assert _mover(cliente, ajena, _columna(esc, EstadoTarea.COMPLETADA)).status_code == 403


def test_columna_de_otro_proyecto_se_rechaza(esc, cliente):
    tarea = TareaFactory(proyecto=esc["proyecto"], responsable=esc["recurso"])
    otra = ProyectoFactory().tablero.columnas.first()
    cliente.force_authenticate(user=esc["usuario"])
    assert _mover(cliente, tarea, otra).status_code == 400
