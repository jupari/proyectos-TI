import datetime
import re

import pytest
from rest_framework.test import APIClient

from apps.catalogos.models import Area
from apps.productos.catalogo import generar_catalog_info
from apps.productos.models import (
    Acceso,
    ContactoProducto,
    DocumentoProducto,
    Instalacion,
    Repositorio,
    VersionProducto,
)
from apps.productos.pdf import generar_pdf_hoja_de_vida
from conftest import crear_usuario_con_rol

from .factories import ClienteFactory, ProductoClienteFactory, ProductoFactory

pytestmark = pytest.mark.django_db

HOY = datetime.date(2026, 6, 15)


def _cliente(rol="PMO", usuario=None):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario or crear_usuario_con_rol(rol))
    return cliente


def _texto(pdf):
    """Texto del PDF sin comprimir, sin espacios: el PDF parte las palabras al justificarlas."""
    literales = b" ".join(re.findall(rb"\((.*?)\)", pdf, re.DOTALL)).decode("latin-1")
    return "".join(literales.split())


def _producto_completo():
    producto = ProductoFactory(
        nombre="Portal de clientes",
        proposito="Atender a los clientes en línea",
        stack="Django, Angular",
        sla="L-V 8 a 5",
        version_actual="1.2.0",
        ciclo_vida="PRODUCCION",
        area=Area.objects.create(codigo="TI", nombre="Tecnología"),
    )
    ProductoClienteFactory(producto=producto, cliente=ClienteFactory(nombre="Acme"))
    Repositorio.objects.create(
        producto=producto, nombre="api-portal", url="https://github.com/acme/api-portal"
    )
    VersionProducto.objects.create(
        producto=producto, version="1.2.0", fecha=HOY, notas="Mejoras de rendimiento"
    )
    instalacion = Instalacion.objects.create(
        producto=producto,
        ambiente="PRODUCCION",
        alojamiento="NUBE",
        url="https://portal.example.com",
    )
    ContactoProducto.objects.create(producto=producto, rol="Soporte", nombre="Ana Soporte")
    DocumentoProducto.objects.create(
        producto=producto,
        tipo="MANUAL_TECNICO",
        titulo="Manual del portal",
        enlace="https://wiki.example/manual",
    )
    Acceso.objects.create(
        instalacion=instalacion,
        tipo="BASE_DATOS",
        usuario="svc_portal_marca",
        donde_vive_la_clave="Bitwarden elemento PORTAL-DB-MARCA",
    )
    return producto


# --- PDF -------------------------------------------------------------------------------------


def test_el_pdf_trae_las_secciones_de_la_hoja_de_vida():
    producto = _producto_completo()

    pdf = generar_pdf_hoja_de_vida(producto, hoy=HOY, comprimir=False)
    texto = _texto(pdf)

    assert pdf.startswith(b"%PDF")
    for esperado in (
        producto.codigo,
        "Portal de clientes",
        "Historia de horas",
        "Acme",
        "api-portal",
        "1.2.0",
        "portal.example.com",
        "Ana Soporte",
        "Manual del portal",
        "No contiene claves",
    ):
        assert "".join(esperado.split()) in texto, esperado


def test_el_pdf_de_un_producto_vacio_se_genera_sin_fallar():
    pdf = generar_pdf_hoja_de_vida(ProductoFactory(), hoy=HOY, comprimir=False)

    texto = _texto(pdf)
    assert pdf.startswith(b"%PDF")
    assert "Sinclientesregistrados" in texto and "Sinrepositoriosregistrados" in texto


def test_los_accesos_solo_salen_si_se_piden_y_nunca_con_clave():
    producto = _producto_completo()

    sin = _texto(generar_pdf_hoja_de_vida(producto, con_accesos=False, hoy=HOY, comprimir=False))
    con = _texto(generar_pdf_hoja_de_vida(producto, con_accesos=True, hoy=HOY, comprimir=False))

    assert "svc_portal_marca" not in sin and "PORTAL-DB-MARCA" not in sin
    assert "svc_portal_marca" in con and "PORTAL-DB-MARCA" in con
    assert "Estedocumentonocontieneclaves" in con


def test_el_texto_de_los_usuarios_no_se_interpreta_como_marcado():
    producto = ProductoFactory(nombre="Portal <b>Y</b> & <font color=red>")
    producto.proposito = "Usa <script>alert(1)</script> & más"
    producto.save()

    pdf = generar_pdf_hoja_de_vida(producto, hoy=HOY, comprimir=False)

    assert pdf.startswith(b"%PDF")
    assert "<b>Y</b>" in _texto(pdf)


def test_el_costo_solo_sale_con_permiso():
    producto = _producto_completo()

    sin = _texto(generar_pdf_hoja_de_vida(producto, con_costos=False, hoy=HOY, comprimir=False))
    con = _texto(generar_pdf_hoja_de_vida(producto, con_costos=True, hoy=HOY, comprimir=False))

    assert "Costoejecutado" not in sin
    assert "Costoejecutado" in con


# --- API del PDF --------------------------------------------------------------------------------


def test_la_api_entrega_el_pdf_a_cualquier_autenticado(roles):
    producto = _producto_completo()

    respuesta = _cliente("CONSULTA").get(f"/api/v1/productos/{producto.id}/hoja-de-vida/exportar/")

    assert respuesta.status_code == 200
    assert respuesta["Content-Type"] == "application/pdf"
    assert respuesta.content.startswith(b"%PDF")
    assert f"hoja-de-vida-{producto.codigo}.pdf" in respuesta["Content-Disposition"]


def test_la_api_no_entrega_el_pdf_sin_sesion(roles):
    producto = ProductoFactory()

    respuesta = APIClient().get(f"/api/v1/productos/{producto.id}/hoja-de-vida/exportar/")

    assert respuesta.status_code in (401, 403)


def test_los_accesos_del_pdf_siguen_la_visibilidad_de_la_aplicacion(roles, monkeypatch):
    producto = _producto_completo()
    capturado = []
    from apps.productos import views

    original = views.generar_pdf_hoja_de_vida

    def espiar(producto_, **opciones):
        capturado.append(opciones)
        return original(producto_, **opciones)

    monkeypatch.setattr(views, "generar_pdf_hoja_de_vida", espiar)
    lider = crear_usuario_con_rol("LIDER")
    otro = crear_usuario_con_rol("LIDER")
    producto.lider_tecnico = lider
    producto.save()
    url = f"/api/v1/productos/{producto.id}/hoja-de-vida/exportar/"

    _cliente(usuario=lider).get(url)
    _cliente(usuario=otro).get(url)
    _cliente("PMO").get(url)
    _cliente("CONSULTA").get(url)

    assert [(c["con_costos"], c["con_accesos"]) for c in capturado] == [
        (False, True),  # el líder del producto ve accesos, no costos
        (False, False),  # otro líder no ve ni accesos ni costos
        (True, True),  # PMO ve todo
        (False, False),
    ]


# --- catalog-info.yaml --------------------------------------------------------------


def test_el_catalog_info_sigue_el_formato_de_backstage():
    producto = _producto_completo()

    yaml = generar_catalog_info(producto)

    assert yaml.startswith("apiVersion: backstage.io/v1alpha1\nkind: Component\nmetadata:\n")
    assert f"  name: {producto.codigo.lower()}-portal-de-clientes\n" in yaml
    assert '  title: "Portal de clientes"\n' in yaml
    assert '  description: "Atender a los clientes en línea"\n' in yaml
    assert "  type: website\n" not in yaml  # el tipo por defecto de la fábrica es «Otro»
    assert "  type: service\n" in yaml
    assert "  lifecycle: production\n" in yaml
    assert '  owner: "group:default/tecnologia"\n' in yaml
    assert '    - url: "https://github.com/acme/api-portal"\n' in yaml
    assert '    - url: "https://portal.example.com"\n' in yaml
    assert '    - url: "https://wiki.example/manual"\n' in yaml


def test_el_catalog_info_nunca_lleva_accesos_ni_claves():
    producto = _producto_completo()

    yaml = generar_catalog_info(producto)

    for prohibido in ("svc_portal_marca", "PORTAL-DB-MARCA", "Bitwarden", "clave"):
        assert prohibido not in yaml


def test_el_catalog_info_escapa_las_comillas_y_el_ciclo_de_vida_se_traduce():
    producto = ProductoFactory(
        nombre='Portal "principal"', ciclo_vida="RETIRADO", tipo="APLICACION_WEB"
    )

    yaml = generar_catalog_info(producto)

    assert '  title: "Portal \\"principal\\""\n' in yaml
    assert "  lifecycle: deprecated\n" in yaml
    assert "  type: website\n" in yaml
    assert '  owner: "unknown"\n' in yaml


def test_la_api_entrega_el_catalog_info(roles):
    producto = _producto_completo()

    respuesta = _cliente("CONSULTA").get(f"/api/v1/productos/{producto.id}/catalog-info/")

    assert respuesta.status_code == 200
    assert respuesta["Content-Type"].startswith("text/yaml")
    assert "catalog-info.yaml" in respuesta["Content-Disposition"]
    assert respuesta.content.decode().startswith("apiVersion: backstage.io/v1alpha1")
