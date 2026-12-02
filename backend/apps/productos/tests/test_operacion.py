import datetime

import pytest
from rest_framework.test import APIClient

from apps.productos.models import Producto
from apps.proyectos.tests.factories import ProyectoFactory
from conftest import crear_usuario_con_rol

from .factories import ClienteFactory, ProductoFactory

pytestmark = pytest.mark.django_db


def _cliente(rol="PMO", usuario=None):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario or crear_usuario_con_rol(rol))
    return cliente


# --- Repositorios ---------------------------------------------------------------


def test_se_registra_un_repositorio_y_se_lista_por_producto(roles):
    producto = ProductoFactory()
    cliente = _cliente()

    creado = cliente.post(
        "/api/v1/repositorios/",
        {
            "producto": str(producto.id),
            "nombre": "backend",
            "proveedor": "GITHUB",
            "rol": "BACKEND",
            "url": "https://github.com/acme/portal-api",
            "rama_produccion": "main",
            "url_ci": "https://github.com/acme/portal-api/actions",
        },
        format="json",
    )
    ajeno = ProductoFactory()
    cliente.post(
        "/api/v1/repositorios/",
        {"producto": str(ajeno.id), "nombre": "otro", "url": "https://github.com/acme/otro"},
        format="json",
    )
    lista = cliente.get("/api/v1/repositorios/", {"producto": str(producto.id)})

    assert creado.status_code == 201
    assert creado.data["rol_etiqueta"] == "Backend"
    assert [r["nombre"] for r in lista.data["results"]] == ["backend"]


@pytest.mark.parametrize(
    "url",
    ["https://usuario:clave@github.com/acme/api", "https://token@github.com/acme/api"],
)
def test_una_direccion_con_credenciales_se_rechaza(roles, url):
    producto = ProductoFactory()

    respuesta = _cliente().post(
        "/api/v1/repositorios/",
        {"producto": str(producto.id), "nombre": "api", "url": url},
        format="json",
    )

    assert respuesta.status_code == 400
    assert "usuario ni clave" in str(respuesta.data)


def test_la_url_del_ci_tampoco_admite_credenciales(roles):
    producto = ProductoFactory()

    respuesta = _cliente().post(
        "/api/v1/repositorios/",
        {
            "producto": str(producto.id),
            "nombre": "api",
            "url": "https://github.com/acme/api",
            "url_ci": "https://ci:secreto@ci.example.com/job",
        },
        format="json",
    )

    assert respuesta.status_code == 400


# --- Versiones --------------------------------------------------------------------


def test_registrar_versiones_actualiza_la_version_actual_con_la_mas_reciente(roles):
    producto = ProductoFactory(version_actual="")
    cliente = _cliente()
    base = {"producto": str(producto.id)}

    cliente.post(
        "/api/v1/versiones-producto/",
        {**base, "version": "1.0.0", "fecha": "2026-02-01"},
        format="json",
    )
    cliente.post(
        "/api/v1/versiones-producto/",
        {**base, "version": "1.1.0", "fecha": "2026-05-01", "notas": "Mejoras"},
        format="json",
    )
    # Una versión con fecha anterior no desplaza a la más reciente.
    cliente.post(
        "/api/v1/versiones-producto/",
        {**base, "version": "0.9.0", "fecha": "2026-01-01"},
        format="json",
    )

    assert Producto.objects.get(pk=producto.id).version_actual == "1.1.0"


def test_borrar_la_ultima_version_vuelve_a_la_anterior(roles):
    producto = ProductoFactory()
    cliente = _cliente()
    base = {"producto": str(producto.id)}
    cliente.post(
        "/api/v1/versiones-producto/",
        {**base, "version": "1.0.0", "fecha": "2026-02-01"},
        format="json",
    )
    ultima = cliente.post(
        "/api/v1/versiones-producto/",
        {**base, "version": "1.1.0", "fecha": "2026-05-01"},
        format="json",
    ).data

    cliente.delete(f"/api/v1/versiones-producto/{ultima['id']}/")

    assert Producto.objects.get(pk=producto.id).version_actual == "1.0.0"


def test_una_version_no_se_repite_en_el_mismo_producto(roles):
    producto = ProductoFactory()
    cuerpo = {"producto": str(producto.id), "version": "1.0.0", "fecha": "2026-02-01"}
    cliente = _cliente()

    primera = cliente.post("/api/v1/versiones-producto/", cuerpo, format="json")
    repetida = cliente.post("/api/v1/versiones-producto/", cuerpo, format="json")
    otra_ficha = cliente.post(
        "/api/v1/versiones-producto/",
        {**cuerpo, "producto": str(ProductoFactory().id)},
        format="json",
    )

    assert primera.status_code == 201
    assert repetida.status_code == 400
    assert otra_ficha.status_code == 201


def test_el_proyecto_de_una_version_debe_ser_del_mismo_producto(roles):
    producto = ProductoFactory()
    propio = ProyectoFactory(producto=producto)
    ajeno = ProyectoFactory(producto=ProductoFactory())
    cliente = _cliente()
    base = {"producto": str(producto.id), "version": "1.0.0", "fecha": "2026-02-01"}

    bien = cliente.post(
        "/api/v1/versiones-producto/", {**base, "proyecto": str(propio.id)}, format="json"
    )
    mal = cliente.post(
        "/api/v1/versiones-producto/",
        {**base, "version": "2.0.0", "proyecto": str(ajeno.id)},
        format="json",
    )

    assert bien.status_code == 201 and bien.data["proyecto_codigo"] == propio.codigo
    assert mal.status_code == 400


# --- Instalaciones -------------------------------------------------------------------


def test_instalacion_en_infraestructura_propia_no_pide_cliente(roles):
    producto = ProductoFactory()

    respuesta = _cliente().post(
        "/api/v1/instalaciones/",
        {
            "producto": str(producto.id),
            "ambiente": "PRODUCCION",
            "alojamiento": "NUBE",
            "proveedor": "Render",
            "region": "Oregon",
            "url": "https://portal.example.com",
            "version_desplegada": "1.1.0",
            "fecha_ultimo_despliegue": "2026-05-02",
            "metodo_despliegue": "CI/CD desde GitHub",
        },
        format="json",
    )

    assert respuesta.status_code == 201
    assert respuesta.data["alojamiento_etiqueta"] == "Nube"
    assert respuesta.data["cliente"] is None


def test_instalacion_en_infraestructura_del_cliente_exige_el_cliente(roles):
    producto = ProductoFactory()
    acme = ClienteFactory(nombre="Acme")
    cliente = _cliente()
    base = {"producto": str(producto.id), "ambiente": "PRODUCCION", "alojamiento": "CLIENTE"}

    sin = cliente.post("/api/v1/instalaciones/", base, format="json")
    con = cliente.post(
        "/api/v1/instalaciones/",
        {
            **base,
            "cliente": str(acme.id),
            "host": "srv-portal-01.acme.local",
            "acceso_como_llegar": "VPN de Acme, luego salto por bastion-01",
        },
        format="json",
    )

    assert sin.status_code == 400 and "cliente" in str(sin.data)
    assert con.status_code == 201 and con.data["cliente_nombre"] == "Acme"


def test_cambiar_a_infraestructura_del_cliente_en_una_edicion_tambien_lo_exige(roles):
    producto = ProductoFactory()
    cliente = _cliente()
    creada = cliente.post(
        "/api/v1/instalaciones/",
        {"producto": str(producto.id), "ambiente": "PRUEBAS", "alojamiento": "PROPIA"},
        format="json",
    ).data

    respuesta = cliente.patch(
        f"/api/v1/instalaciones/{creada['id']}/", {"alojamiento": "CLIENTE"}, format="json"
    )

    assert respuesta.status_code == 400


def test_la_url_de_una_instalacion_no_admite_credenciales(roles):
    producto = ProductoFactory()

    respuesta = _cliente().post(
        "/api/v1/instalaciones/",
        {
            "producto": str(producto.id),
            "ambiente": "PRODUCCION",
            "alojamiento": "NUBE",
            "url": "https://admin:1234@portal.example.com",
        },
        format="json",
    )

    assert respuesta.status_code == 400


def test_se_filtran_instalaciones_por_ambiente_y_alojamiento(roles):
    producto = ProductoFactory()
    acme = ClienteFactory()
    cliente = _cliente()
    for ambiente, alojamiento, cli in (
        ("PRODUCCION", "NUBE", None),
        ("PRUEBAS", "PROPIA", None),
        ("PRODUCCION", "CLIENTE", str(acme.id)),
    ):
        cliente.post(
            "/api/v1/instalaciones/",
            {
                "producto": str(producto.id),
                "ambiente": ambiente,
                "alojamiento": alojamiento,
                "cliente": cli,
            },
            format="json",
        )

    en_cliente = cliente.get(
        "/api/v1/instalaciones/", {"producto": str(producto.id), "alojamiento": "CLIENTE"}
    )
    produccion = cliente.get(
        "/api/v1/instalaciones/", {"producto": str(producto.id), "ambiente": "PRODUCCION"}
    )

    assert en_cliente.data["count"] == 1
    assert produccion.data["count"] == 2


# --- Contactos -------------------------------------------------------------------------


def test_contactos_se_ordenan_por_el_orden_de_escalamiento(roles):
    producto = ProductoFactory()
    cliente = _cliente()
    for rol, orden in (("Segundo nivel", 2), ("Primer nivel", 1), ("Responsable del producto", 3)):
        cliente.post(
            "/api/v1/contactos-producto/",
            {
                "producto": str(producto.id),
                "rol": rol,
                "nombre": "Ana",
                "correo": "ana@empresa.com",
                "canal": "Teams: Soporte TI",
                "orden": orden,
            },
            format="json",
        )

    lista = cliente.get("/api/v1/contactos-producto/", {"producto": str(producto.id)})

    assert [c["rol"] for c in lista.data["results"]] == [
        "Primer nivel",
        "Segundo nivel",
        "Responsable del producto",
    ]


# --- Permisos -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ruta,cuerpo",
    [
        ("repositorios", {"nombre": "x", "url": "https://github.com/acme/x"}),
        ("versiones-producto", {"version": "1.0.0", "fecha": "2026-01-01"}),
        ("instalaciones", {"ambiente": "PRODUCCION", "alojamiento": "PROPIA"}),
        ("contactos-producto", {"rol": "Soporte", "nombre": "Ana"}),
    ],
)
def test_leen_todos_crean_los_responsables_y_borran_admin_y_pmo(roles, ruta, cuerpo):
    lider = crear_usuario_con_rol("LIDER")
    ajeno = crear_usuario_con_rol("LIDER")
    producto = ProductoFactory(lider_tecnico=lider)
    cuerpo = {**cuerpo, "producto": str(producto.id)}
    url = f"/api/v1/{ruta}/"

    del_lider = _cliente(usuario=lider).post(url, cuerpo, format="json")
    del_ajeno = _cliente(usuario=ajeno).post(url, cuerpo, format="json")
    consulta = _cliente("CONSULTA")

    assert del_lider.status_code == 201
    assert del_ajeno.status_code == 403
    assert consulta.get(url).status_code == 200
    assert consulta.post(url, cuerpo, format="json").status_code == 403
    assert _cliente(usuario=lider).delete(f"{url}{del_lider.data['id']}/").status_code == 403
    assert _cliente("PMO").delete(f"{url}{del_lider.data['id']}/").status_code == 204


def test_el_dueno_del_producto_tambien_puede_registrar_instalaciones(roles):
    dueno = crear_usuario_con_rol("RECURSO")
    producto = ProductoFactory(propietario=dueno)

    respuesta = _cliente(usuario=dueno).post(
        "/api/v1/instalaciones/",
        {
            "producto": str(producto.id),
            "ambiente": "DESARROLLO",
            "alojamiento": "PROPIA",
            "fecha_ultimo_despliegue": datetime.date(2026, 3, 1).isoformat(),
        },
        format="json",
    )

    assert respuesta.status_code == 201
