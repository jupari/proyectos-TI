import pytest
from rest_framework.test import APIClient

from apps.core.choices import CicloVidaProducto, EstadoProyecto
from apps.productos.models import Producto
from apps.proyectos.tests.factories import ProyectoFactory
from conftest import crear_usuario_con_rol

from .factories import ClienteFactory, ProductoClienteFactory, ProductoFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def cliente():
    return APIClient()


def _como(cliente, codigo_rol):
    cliente.force_authenticate(user=crear_usuario_con_rol(codigo_rol))
    return cliente


@pytest.mark.parametrize("codigo_rol", ["ADMIN", "PMO", "LIDER", "RECURSO", "CONSULTA"])
def test_cualquier_autenticado_lista_productos(roles, cliente, codigo_rol):
    ProductoFactory()

    respuesta = _como(cliente, codigo_rol).get("/api/v1/productos/")

    assert respuesta.status_code == 200
    assert respuesta.data["count"] == 1


def test_sin_sesion_no_lista_productos(roles, cliente):
    assert cliente.get("/api/v1/productos/").status_code in (401, 403)


@pytest.mark.parametrize(
    ("codigo_rol", "esperado"),
    [("ADMIN", 201), ("PMO", 201), ("LIDER", 403), ("RECURSO", 403), ("CONSULTA", 403)],
)
def test_solo_admin_y_pmo_crean_productos(roles, cliente, codigo_rol, esperado):
    respuesta = _como(cliente, codigo_rol).post(
        "/api/v1/productos/",
        {"nombre": "Portal de clientes", "tipo": "APLICACION_WEB"},
        format="json",
    )

    assert respuesta.status_code == esperado


def test_el_codigo_lo_genera_el_servidor_y_no_se_repite(roles, cliente):
    _como(cliente, "PMO")

    primero = cliente.post("/api/v1/productos/", {"nombre": "Uno", "codigo": "XXX"}, format="json")
    segundo = cliente.post("/api/v1/productos/", {"nombre": "Dos"}, format="json")

    assert primero.data["codigo"] == "PRD-0001"
    assert segundo.data["codigo"] == "PRD-0002"
    assert primero.data["ciclo_vida"] == CicloVidaProducto.EN_DESARROLLO


def test_actualiza_el_ciclo_de_vida_y_borra_logicamente(roles, cliente):
    producto = ProductoFactory()
    _como(cliente, "ADMIN")

    cambio = cliente.patch(
        f"/api/v1/productos/{producto.id}/", {"ciclo_vida": "PRODUCCION"}, format="json"
    )
    borrado = cliente.delete(f"/api/v1/productos/{producto.id}/")

    assert cambio.status_code == 200 and cambio.data["ciclo_vida"] == "PRODUCCION"
    assert borrado.status_code == 204
    assert Producto.objects.get(pk=producto.id).activo is False
    assert cliente.get("/api/v1/productos/").data["count"] == 0


def test_filtra_por_ciclo_de_vida_y_por_cliente_y_busca_por_nombre(roles, cliente):
    produccion = ProductoFactory(nombre="Facturación", ciclo_vida=CicloVidaProducto.PRODUCCION)
    ProductoFactory(nombre="Portal")
    usuario = ClienteFactory(nombre="Acme")
    ProductoClienteFactory(producto=produccion, cliente=usuario)
    _como(cliente, "CONSULTA")

    por_ciclo = cliente.get("/api/v1/productos/", {"ciclo_vida": "PRODUCCION"})
    por_cliente = cliente.get("/api/v1/productos/", {"cliente": str(usuario.id)})
    por_texto = cliente.get("/api/v1/productos/", {"search": "portal"})

    assert [p["nombre"] for p in por_ciclo.data["results"]] == ["Facturación"]
    assert [p["nombre"] for p in por_cliente.data["results"]] == ["Facturación"]
    assert [p["nombre"] for p in por_texto.data["results"]] == ["Portal"]


def test_el_detalle_trae_proyectos_y_clientes(roles, cliente):
    producto = ProductoFactory()
    proyecto = ProyectoFactory(producto=producto)
    ProductoClienteFactory(producto=producto, cliente=ClienteFactory(nombre="Acme"))

    respuesta = _como(cliente, "CONSULTA").get(f"/api/v1/productos/{producto.id}/")

    assert [p["codigo"] for p in respuesta.data["proyectos"]] == [proyecto.codigo]
    assert respuesta.data["clientes"][0]["cliente_nombre"] == "Acme"


def test_un_cliente_no_se_asocia_dos_veces_al_mismo_producto(roles, cliente):
    producto = ProductoFactory()
    acme = ClienteFactory()
    _como(cliente, "PMO")
    cuerpo = {"producto": str(producto.id), "cliente": str(acme.id), "version_entregada": "1.0"}

    primero = cliente.post("/api/v1/clientes-producto/", cuerpo, format="json")
    repetido = cliente.post("/api/v1/clientes-producto/", cuerpo, format="json")

    assert primero.status_code == 201
    assert repetido.status_code == 400


def test_crud_de_clientes_solo_para_admin_y_pmo(roles, cliente):
    assert (
        _como(cliente, "LIDER").post("/api/v1/clientes/", {"nombre": "Acme"}).status_code == 403
    )
    creado = _como(cliente, "PMO").post(
        "/api/v1/clientes/", {"nombre": "Acme", "nit": "900123456-1"}, format="json"
    )
    repetido = cliente.post("/api/v1/clientes/", {"nombre": "Acme"}, format="json")

    assert creado.status_code == 201
    assert repetido.status_code == 400


def test_crear_producto_desde_el_proyecto_lo_enlaza_con_sus_datos(roles, cliente):
    proyecto = ProyectoFactory(
        nombre="Portal", objetivo="Atender clientes", estado=EstadoProyecto.PRODUCCION_SOPORTE,
        en_soporte=True,
    )
    _como(cliente, "PMO")

    respuesta = cliente.post(f"/api/v1/proyectos/{proyecto.id}/crear-producto/")

    assert respuesta.status_code == 201
    assert respuesta.data["nombre"] == "Portal"
    assert respuesta.data["proposito"] == "Atender clientes"
    assert respuesta.data["ciclo_vida"] == CicloVidaProducto.SOPORTE
    proyecto.refresh_from_db()
    assert proyecto.producto_id is not None
    detalle = cliente.get(f"/api/v1/proyectos/{proyecto.id}/")
    assert detalle.data["producto_nombre"] == "Portal"
    assert detalle.data["producto_codigo"] == respuesta.data["codigo"]


def test_no_se_crea_un_segundo_producto_para_el_mismo_proyecto(roles, cliente):
    proyecto = ProyectoFactory(producto=ProductoFactory())

    respuesta = _como(cliente, "ADMIN").post(f"/api/v1/proyectos/{proyecto.id}/crear-producto/")

    assert respuesta.status_code == 409


def test_solo_admin_y_pmo_crean_el_producto_desde_el_proyecto(roles, cliente):
    proyecto = ProyectoFactory()
    lider = crear_usuario_con_rol("LIDER")
    proyecto.gerente = lider
    proyecto.save()
    cliente.force_authenticate(user=lider)

    respuesta = cliente.post(f"/api/v1/proyectos/{proyecto.id}/crear-producto/")

    assert respuesta.status_code == 403
