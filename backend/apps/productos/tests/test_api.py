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
    assert _como(cliente, "LIDER").post("/api/v1/clientes/", {"nombre": "Acme"}).status_code == 403
    creado = _como(cliente, "PMO").post(
        "/api/v1/clientes/", {"nombre": "Acme", "nit": "900123456-1"}, format="json"
    )
    repetido = cliente.post("/api/v1/clientes/", {"nombre": "Acme"}, format="json")

    assert creado.status_code == 201
    assert repetido.status_code == 400


def test_crear_producto_desde_el_proyecto_lo_enlaza_con_sus_datos(roles, cliente):
    proyecto = ProyectoFactory(
        nombre="Portal",
        objetivo="Atender clientes",
        estado=EstadoProyecto.PRODUCCION_SOPORTE,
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


def test_un_cliente_usa_varios_productos_con_un_alias_distinto_en_cada_uno(roles, cliente):
    acme = ClienteFactory(nombre="Acme")
    portal, facturacion = ProductoFactory(), ProductoFactory()
    _como(cliente, "PMO")

    uno = cliente.post(
        "/api/v1/clientes-producto/",
        {"producto": str(portal.id), "cliente": str(acme.id), "alias": "Portal Acme"},
        format="json",
    )
    dos = cliente.post(
        "/api/v1/clientes-producto/",
        {
            "producto": str(facturacion.id),
            "cliente": str(acme.id),
            "alias": "Facturación electrónica",
        },
        format="json",
    )
    detalle = cliente.get(f"/api/v1/clientes/{acme.id}/")

    assert uno.status_code == 201 and dos.status_code == 201
    assert uno.data["alias"] == "Portal Acme"
    assert {p["alias"] for p in detalle.data["productos"]} == {
        "Portal Acme",
        "Facturación electrónica",
    }
    assert {p["producto_codigo"] for p in detalle.data["productos"]} == {
        portal.codigo,
        facturacion.codigo,
    }


def test_el_alias_se_ve_en_la_ficha_del_producto_y_se_busca_en_clientes(roles, cliente):
    producto = ProductoFactory()
    acme = ClienteFactory(nombre="Acme")
    otro = ClienteFactory(nombre="Zeta")
    ProductoClienteFactory(producto=producto, cliente=acme, alias="Portal Acme")
    ProductoClienteFactory(producto=producto, cliente=otro)
    _como(cliente, "CONSULTA")

    ficha = cliente.get(f"/api/v1/productos/{producto.id}/")
    busqueda = cliente.get("/api/v1/clientes/", {"search": "Portal Acme"})

    assert {c["cliente_nombre"]: c["alias"] for c in ficha.data["clientes"]} == {
        "Acme": "Portal Acme",
        "Zeta": "",
    }
    assert [c["nombre"] for c in busqueda.data["results"]] == ["Acme"]


def test_se_edita_el_alias_de_un_cliente_ya_asociado(roles, cliente):
    asociacion = ProductoClienteFactory(alias="")
    _como(cliente, "PMO")

    respuesta = cliente.patch(
        f"/api/v1/clientes-producto/{asociacion.id}/", {"alias": "Mi portal"}, format="json"
    )

    assert respuesta.status_code == 200 and respuesta.data["alias"] == "Mi portal"


def test_no_se_borra_un_cliente_que_usa_productos(roles, cliente):
    acme = ClienteFactory(nombre="Acme")
    asociacion = ProductoClienteFactory(cliente=acme)
    libre = ClienteFactory(nombre="Libre")
    _como(cliente, "PMO")

    bloqueado = cliente.delete(f"/api/v1/clientes/{acme.id}/")
    cliente.delete(f"/api/v1/clientes-producto/{asociacion.id}/")
    ya_sin_productos = cliente.delete(f"/api/v1/clientes/{acme.id}/")
    sin_uso = cliente.delete(f"/api/v1/clientes/{libre.id}/")

    assert bloqueado.status_code == 409
    assert "usa 1 producto" in str(bloqueado.data)
    assert ya_sin_productos.status_code == 204 and sin_uso.status_code == 204


def test_la_vitrina_guarda_captura_y_beneficios_y_muestra_el_correo_del_propietario(roles, cliente):
    producto = ProductoFactory()
    _como(cliente, "PMO")

    respuesta = cliente.patch(
        f"/api/v1/productos/{producto.id}/",
        {
            "captura_url": "https://cdn.ejemplo.co/portal.png",
            "beneficios": [
                {"titulo": " Recaudo digital ", "texto": "En línea."},
                {"titulo": "", "texto": ""},
            ],
        },
        format="json",
    )

    assert respuesta.status_code == 200
    assert respuesta.data["captura_url"] == "https://cdn.ejemplo.co/portal.png"
    assert respuesta.data["beneficios"] == [{"titulo": "Recaudo digital", "texto": "En línea."}]
    ficha = cliente.get(f"/api/v1/productos/{producto.id}/")
    assert ficha.data["propietario_correo"] is None


def test_la_captura_no_lleva_credenciales_y_los_beneficios_son_maximo_tres(roles, cliente):
    producto = ProductoFactory()
    _como(cliente, "PMO")

    con_clave = cliente.patch(
        f"/api/v1/productos/{producto.id}/",
        {"captura_url": "https://usuario:clave@sitio.co/a.png"},
        format="json",
    )
    muchos = cliente.patch(
        f"/api/v1/productos/{producto.id}/",
        {"beneficios": [{"titulo": str(n), "texto": "x"} for n in range(4)]},
        format="json",
    )

    assert con_clave.status_code == 400 and "captura_url" in con_clave.data["error"]["detalles"]
    assert muchos.status_code == 400 and "beneficios" in muchos.data["error"]["detalles"]


def test_no_se_elimina_un_producto_con_proyectos_y_si_cuando_ya_no_los_tiene(roles, cliente):
    sidet, enigma = ProductoFactory(nombre="SIDET"), ProductoFactory(nombre="EnigmaImpuestos")
    proyecto = ProyectoFactory(producto=sidet)
    _como(cliente, "PMO")

    bloqueado = cliente.delete(f"/api/v1/productos/{sidet.id}/")
    movido = cliente.patch(
        f"/api/v1/proyectos/{proyecto.id}/", {"producto": str(enigma.id)}, format="json"
    )
    borrado = cliente.delete(f"/api/v1/productos/{sidet.id}/")

    assert bloqueado.status_code == 409
    assert movido.status_code == 200
    assert borrado.status_code == 204
    proyecto.refresh_from_db()
    assert proyecto.producto_id == enigma.id
    assert not Producto.objects.get(id=sidet.id).activo
