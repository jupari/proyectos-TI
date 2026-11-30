import datetime
import io

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.core.choices import EstadoAprobacion
from apps.ejecucion.tests.factories import RegistroEjecucionFactory
from apps.proyectos.models import Proyecto
from apps.proyectos.tests.factories import ProyectoFactory
from apps.recursos.tests.factories import AsignacionRecursoFactory, RecursoFactory
from apps.tablero.proyeccion import proyeccion_recursos, semanas_desde
from conftest import crear_usuario_con_rol

pytestmark = pytest.mark.django_db

LUNES = datetime.date(2026, 3, 2)


def _asignar(proyecto, recurso, horas, desde, hasta, rol="Desarrollador"):
    return AsignacionRecursoFactory(
        proyecto=proyecto,
        recurso=recurso,
        rol_en_proyecto=rol,
        fecha_desde=desde,
        fecha_hasta=hasta,
        horas_planeadas=horas,
    )


def test_las_semanas_son_bloques_de_siete_dias_desde_la_fecha():
    semanas = semanas_desde(datetime.date(2026, 3, 4), 3)

    assert semanas[0] == (datetime.date(2026, 3, 4), datetime.date(2026, 3, 10))
    assert semanas[1][0] == datetime.date(2026, 3, 11)
    assert len(semanas) == 3


def test_planeado_reparte_las_horas_de_la_asignacion_por_dias_entre_semanas():
    proyecto = ProyectoFactory()
    ana = RecursoFactory(nombre="Ana")
    # 14 días (dos semanas completas) con 28 horas: 14 por semana.
    _asignar(proyecto, ana, 28, LUNES, LUNES + datetime.timedelta(days=13))

    datos = proyeccion_recursos(Proyecto.objects.all(), LUNES, 3)

    fila = datos["proyectos"][0]["recursos"][0]
    assert fila["nombre"] == "Ana" and fila["rol"] == "Desarrollador"
    assert fila["horas"] == [14.0, 14.0, 0.0]
    assert fila["total"] == 28.0
    assert datos["totales"] == {"horas": [14.0, 14.0, 0.0], "total": 28.0}


def test_planeado_suma_los_recursos_por_proyecto_y_omite_proyectos_sin_horas():
    uno, dos, vacio = ProyectoFactory(), ProyectoFactory(), ProyectoFactory()
    ana, luis = RecursoFactory(nombre="Ana"), RecursoFactory(nombre="Luis")
    fin = LUNES + datetime.timedelta(days=6)
    _asignar(uno, ana, 10, LUNES, fin)
    _asignar(uno, luis, 5, LUNES, fin)
    _asignar(dos, ana, 7, LUNES, fin)

    datos = proyeccion_recursos(Proyecto.objects.all(), LUNES, 1)

    ids = [p["id"] for p in datos["proyectos"]]
    assert str(vacio.id) not in ids and len(ids) == 2
    por_id = {p["id"]: p for p in datos["proyectos"]}
    assert por_id[str(uno.id)]["horas"] == [15.0]
    assert [r["nombre"] for r in por_id[str(uno.id)]["recursos"]] == ["Ana", "Luis"]
    assert datos["totales"]["total"] == 22.0


def test_ejecutado_cuenta_solo_lo_aprobado_en_la_semana_de_su_periodo():
    proyecto = ProyectoFactory()
    ana = RecursoFactory(nombre="Ana")
    for dia, horas, estado in (
        (LUNES, 6, EstadoAprobacion.APROBADO),
        (LUNES + datetime.timedelta(days=8), 4, EstadoAprobacion.APROBADO),
        (LUNES + datetime.timedelta(days=1), 3, EstadoAprobacion.ENVIADO),
    ):
        RegistroEjecucionFactory(
            proyecto=proyecto,
            recurso=ana,
            tarea=None,
            periodicidad="DIARIA",
            periodo_inicio=dia,
            periodo_fin=dia,
            horas=horas,
            estado_aprobacion=estado,
        )

    datos = proyeccion_recursos(Proyecto.objects.all(), LUNES, 2, ver="ejecutado")

    assert datos["ver"] == "ejecutado"
    assert datos["proyectos"][0]["recursos"][0]["horas"] == [6.0, 4.0]


def test_api_valida_parametros_y_respeta_el_alcance(roles):
    admin = crear_usuario_con_rol("ADMIN")
    cliente = APIClient()
    cliente.force_authenticate(admin)
    proyecto = ProyectoFactory()
    _asignar(proyecto, RecursoFactory(), 12, LUNES, LUNES + datetime.timedelta(days=6))

    bien = cliente.get("/api/v1/tablero/proyeccion/", {"desde": "2026-03-02", "semanas": 4})
    assert bien.status_code == 200
    assert len(bien.json()["semanas"]) == 4
    assert cliente.get("/api/v1/tablero/proyeccion/", {"semanas": 99}).status_code == 400
    assert cliente.get("/api/v1/tablero/proyeccion/", {"ver": "otra"}).status_code == 400
    assert cliente.get("/api/v1/tablero/proyeccion/", {"desde": "x"}).status_code == 400

    sin_acceso = APIClient()
    assert sin_acceso.get("/api/v1/tablero/proyeccion/").status_code in (401, 403)


def test_exportar_excel_trae_proyectos_recursos_y_total(roles):
    admin = crear_usuario_con_rol("ADMIN")
    cliente = APIClient()
    cliente.force_authenticate(admin)
    proyecto = ProyectoFactory(codigo="PRY-1", nombre="Portal")
    _asignar(proyecto, RecursoFactory(nombre="Ana"), 14, LUNES, LUNES + datetime.timedelta(days=13))

    respuesta = cliente.get(
        "/api/v1/tablero/proyeccion/exportar/", {"desde": "2026-03-02", "semanas": 2}
    )

    assert respuesta.status_code == 200
    hoja = load_workbook(io.BytesIO(respuesta.content))["Proyección"]
    filas = list(hoja.iter_rows(values_only=True))
    assert filas[2][:3] == ("Proyecto", "Recurso", "Rol")
    assert filas[3][0] == "PRY-1 — Portal" and filas[3][3:5] == (7.0, 7.0)
    assert filas[4][1:3] == ("Ana", "Desarrollador") and filas[4][3:5] == (7.0, 7.0)
    assert filas[-1][0] == "Total general" and filas[-1][3:5] == (7.0, 7.0)
