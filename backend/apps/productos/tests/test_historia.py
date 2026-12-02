import datetime
import io

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.core.choices import EstadoAprobacion
from apps.ejecucion.tests.factories import RegistroEjecucionFactory
from apps.productos.historia import historia_horas
from apps.proyectos.tests.factories import ProyectoFactory
from apps.recursos.tests.factories import AsignacionRecursoFactory, RecursoFactory
from conftest import crear_usuario_con_rol

from .factories import ProductoFactory

pytestmark = pytest.mark.django_db


def _registro(proyecto, recurso, dia, horas, estado=EstadoAprobacion.APROBADO):
    return RegistroEjecucionFactory(
        proyecto=proyecto,
        recurso=recurso,
        tarea=None,
        periodicidad="DIARIA",
        periodo_inicio=dia,
        periodo_fin=dia,
        horas=horas,
        valor_hora_aplicado=10000,
        estado_aprobacion=estado,
    )


def test_suma_solo_lo_aprobado_de_todos_los_proyectos_del_producto():
    producto = ProductoFactory()
    uno = ProyectoFactory(producto=producto)
    dos = ProyectoFactory(producto=producto)
    otro = ProyectoFactory(producto=ProductoFactory())
    ana = RecursoFactory(nombre="Ana")
    _registro(uno, ana, datetime.date(2026, 1, 10), 8)
    _registro(dos, ana, datetime.date(2026, 2, 10), 4)
    _registro(uno, ana, datetime.date(2026, 2, 11), 3, estado=EstadoAprobacion.ENVIADO)
    _registro(otro, ana, datetime.date(2026, 2, 12), 99)

    datos = historia_horas(producto)

    assert datos["resumen"]["horas_ejecutadas"] == 12.0
    assert [p["horas_ejecutadas"] for p in datos["por_proyecto"]] == [8.0, 4.0]
    assert datos["por_recurso"][0]["nombre"] == "Ana" and datos["por_recurso"][0]["horas"] == 12.0


def test_los_meses_son_continuos_y_separan_construccion_de_mantenimiento():
    producto = ProductoFactory(fecha_produccion=datetime.date(2026, 3, 1))
    proyecto = ProyectoFactory(producto=producto)
    ana = RecursoFactory()
    _registro(proyecto, ana, datetime.date(2026, 1, 15), 10)
    _registro(proyecto, ana, datetime.date(2026, 3, 5), 6)

    datos = historia_horas(producto)

    assert [m["mes"] for m in datos["por_mes"]] == ["2026-01", "2026-02", "2026-03"]
    assert [m["construccion"] for m in datos["por_mes"]] == [10.0, 0.0, 0.0]
    assert [m["posproduccion"] for m in datos["por_mes"]] == [0.0, 0.0, 6.0]
    assert datos["resumen"]["horas_construccion"] == 10.0
    assert datos["resumen"]["horas_posproduccion"] == 6.0
    assert datos["resumen"]["primer_mes"] == "2026-01"


def test_sin_fecha_de_produccion_todo_cuenta_como_construccion():
    producto = ProductoFactory(fecha_produccion=None)
    proyecto = ProyectoFactory(producto=producto)
    _registro(proyecto, RecursoFactory(), datetime.date(2026, 5, 4), 5)

    resumen = historia_horas(producto)["resumen"]

    assert resumen["horas_construccion"] == 5.0 and resumen["horas_posproduccion"] == 0.0


def test_compara_con_las_horas_planeadas_y_no_divide_por_cero():
    producto = ProductoFactory()
    con_plan = ProyectoFactory(producto=producto)
    sin_plan = ProyectoFactory(producto=producto)
    ana = RecursoFactory()
    AsignacionRecursoFactory(proyecto=con_plan, recurso=ana, horas_planeadas=100)
    _registro(con_plan, ana, datetime.date(2026, 2, 2), 25)
    _registro(sin_plan, ana, datetime.date(2026, 2, 3), 5)

    datos = historia_horas(producto)

    por_codigo = {p["codigo"]: p for p in datos["por_proyecto"]}
    assert por_codigo[con_plan.codigo]["pct_horas"] == 25.0
    assert por_codigo[sin_plan.codigo]["pct_horas"] is None
    assert datos["resumen"]["horas_planeadas"] == 100.0


def test_un_producto_sin_horas_devuelve_listas_vacias():
    datos = historia_horas(ProductoFactory())

    assert datos["por_mes"] == [] and datos["por_recurso"] == []
    assert datos["resumen"]["horas_ejecutadas"] == 0.0
    assert datos["resumen"]["primer_mes"] is None


def test_los_costos_solo_salen_si_se_piden():
    producto = ProductoFactory()
    proyecto = ProyectoFactory(producto=producto)
    _registro(proyecto, RecursoFactory(), datetime.date(2026, 2, 2), 3)

    sin = historia_horas(producto)
    con = historia_horas(producto, con_costos=True)

    assert sin["resumen"]["costo_ejecutado"] is None and sin["por_recurso"][0]["costo"] is None
    assert con["resumen"]["costo_ejecutado"] == 30000.0
    assert con["por_perfil"][0]["costo"] == 30000.0


@pytest.mark.parametrize(("rol", "ve_costos"), [("ADMIN", True), ("PMO", True), ("LIDER", False)])
def test_la_api_oculta_los_costos_a_quien_no_es_admin_ni_pmo(roles, rol, ve_costos):
    producto = ProductoFactory()
    proyecto = ProyectoFactory(producto=producto)
    _registro(proyecto, RecursoFactory(), datetime.date(2026, 2, 2), 3)
    cliente = APIClient()
    cliente.force_authenticate(crear_usuario_con_rol(rol))

    respuesta = cliente.get(f"/api/v1/productos/{producto.id}/historia-horas/")

    assert respuesta.status_code == 200
    assert respuesta.data["puede_ver_costos"] is ve_costos
    assert (respuesta.data["resumen"]["costo_ejecutado"] is not None) is ve_costos


def test_exportar_excel_trae_las_hojas_y_respeta_los_costos(roles):
    producto = ProductoFactory(nombre="Portal")
    proyecto = ProyectoFactory(producto=producto)
    _registro(proyecto, RecursoFactory(nombre="Ana"), datetime.date(2026, 2, 2), 3)
    cliente = APIClient()

    cliente.force_authenticate(crear_usuario_con_rol("PMO"))
    con = load_workbook(
        io.BytesIO(cliente.get(f"/api/v1/productos/{producto.id}/historia-horas/exportar/").content)
    )
    cliente.force_authenticate(crear_usuario_con_rol("LIDER"))
    sin = load_workbook(
        io.BytesIO(cliente.get(f"/api/v1/productos/{producto.id}/historia-horas/exportar/").content)
    )

    assert con.sheetnames == ["Resumen", "Por mes", "Por proyecto", "Por persona"]
    assert [c.value for c in con["Por persona"][1]] == ["Persona", "Perfil", "Horas", "Costo"]
    assert [c.value for c in sin["Por persona"][1]] == ["Persona", "Perfil", "Horas"]
    assert con["Por persona"]["A2"].value == "Ana" and con["Por persona"]["C2"].value == 3.0
