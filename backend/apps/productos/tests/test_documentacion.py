import datetime

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.core.choices import TipoDocumentoProducto as Tipo
from apps.productos.documentacion import lista_de_verificacion
from apps.productos.models import DocumentoProducto
from conftest import crear_usuario_con_rol

from .factories import ProductoFactory

pytestmark = pytest.mark.django_db

OBLIGATORIOS = 5


@pytest.fixture(autouse=True)
def _almacenamiento_temporal(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)


def _pdf(nombre="manual.pdf", contenido=b"%PDF-1.4 contenido"):
    return SimpleUploadedFile(nombre, contenido, content_type="application/pdf")


def _cliente(rol="PMO", usuario=None):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario or crear_usuario_con_rol(rol))
    return cliente


def _crear_enlace(producto, tipo=Tipo.MANUAL_TECNICO, **extra):
    return DocumentoProducto.objects.create(
        producto=producto, tipo=tipo, titulo=f"Doc {tipo}", enlace="https://wiki.example/x", **extra
    )


def test_lista_de_verificacion_sin_documentos():
    datos = lista_de_verificacion(ProductoFactory())

    assert datos["completitud"]["obligatorios_total"] == OBLIGATORIOS
    assert datos["completitud"]["obligatorios_cumplidos"] == 0
    assert datos["completitud"]["porcentaje"] == 0
    assert "Manual técnico" in datos["completitud"]["faltantes"]
    assert all(not t["cumplido"] for t in datos["tipos"])


def test_cada_documento_vigente_cumple_su_tipo_y_se_calcula_el_porcentaje():
    producto = ProductoFactory()
    _crear_enlace(producto, Tipo.MANUAL_TECNICO)
    _crear_enlace(producto, Tipo.MANUAL_DESPLIEGUE)
    _crear_enlace(producto, Tipo.MANUAL_USUARIO)  # recomendado: no cuenta en el porcentaje

    completitud = lista_de_verificacion(producto)["completitud"]

    assert completitud["obligatorios_cumplidos"] == 2
    assert completitud["porcentaje"] == 40
    assert len(completitud["faltantes"]) == 3


def test_una_version_antigua_no_cuenta_y_otro_producto_tampoco():
    producto = ProductoFactory()
    _crear_enlace(producto, Tipo.MANUAL_TECNICO, es_version_vigente=False)
    _crear_enlace(ProductoFactory(), Tipo.MANUAL_OPERACION)

    assert lista_de_verificacion(producto)["completitud"]["obligatorios_cumplidos"] == 0


def test_un_documento_sin_revisar_en_un_ano_se_marca_desactualizado():
    producto = ProductoFactory()
    documento = _crear_enlace(producto, revisado_en=datetime.date(2025, 1, 10))

    hoy = datetime.date(2026, 6, 1)
    datos = lista_de_verificacion(producto, hoy=hoy)
    reciente = lista_de_verificacion(producto, hoy=datetime.date(2025, 6, 1))

    marcado = next(t for t in datos["tipos"] if t["tipo"] == Tipo.MANUAL_TECNICO)
    assert marcado["documentos"][0]["id"] == str(documento.id)
    assert marcado["documentos"][0]["desactualizado"] is True
    assert datos["completitud"]["desactualizados"] == 1
    assert reciente["completitud"]["desactualizados"] == 0


def test_se_sube_un_archivo_y_la_api_no_expone_su_ruta(roles):
    producto = ProductoFactory()

    respuesta = _cliente().post(
        "/api/v1/documentos-producto/",
        {
            "producto": str(producto.id),
            "tipo": "MANUAL_TECNICO",
            "titulo": "Manual",
            "archivo": _pdf(),
        },
        format="multipart",
    )

    assert respuesta.status_code == 201
    assert respuesta.data["tiene_archivo"] is True
    assert respuesta.data["nombre_original"] == "manual.pdf"
    assert "archivo" not in respuesta.data
    assert len(DocumentoProducto.objects.get().hash_sha256) == 64


def test_se_guarda_un_enlace_y_se_exige_archivo_o_enlace(roles):
    producto = ProductoFactory()
    cliente = _cliente()
    base = {"producto": str(producto.id), "tipo": "ARQUITECTURA_SOFTWARE", "titulo": "Arquitectura"}

    bien = cliente.post(
        "/api/v1/documentos-producto/",
        {**base, "enlace": "https://wiki.example/arq"},
        format="json",
    )
    vacio = cliente.post("/api/v1/documentos-producto/", base, format="json")
    peligroso = cliente.post(
        "/api/v1/documentos-producto/", {**base, "enlace": "javascript:alert(1)"}, format="json"
    )

    assert bien.status_code == 201 and bien.data["tiene_archivo"] is False
    assert vacio.status_code == 400
    assert peligroso.status_code == 400


def test_extension_no_permitida_se_rechaza(roles):
    producto = ProductoFactory()

    respuesta = _cliente().post(
        "/api/v1/documentos-producto/",
        {
            "producto": str(producto.id),
            "tipo": "OTRO",
            "titulo": "Ejecutable",
            "archivo": SimpleUploadedFile("virus.exe", b"MZ"),
        },
        format="multipart",
    )

    assert respuesta.status_code == 400


def test_nueva_version_deja_vigente_solo_la_ultima_y_descarga_el_archivo(roles):
    producto = ProductoFactory()
    cliente = _cliente()
    creado = cliente.post(
        "/api/v1/documentos-producto/",
        {
            "producto": str(producto.id),
            "tipo": "MANUAL_TECNICO",
            "titulo": "Manual",
            "archivo": _pdf(),
        },
        format="multipart",
    ).data

    nueva = cliente.post(
        f"/api/v1/documentos-producto/{creado['id']}/nueva-version/",
        {"archivo": _pdf("manual-v2.pdf", b"%PDF-1.4 segunda")},
        format="multipart",
    )

    assert nueva.status_code == 201 and nueva.data["version"] == 2
    vigentes = cliente.get("/api/v1/documentos-producto/", {"producto": str(producto.id)})
    assert [d["version"] for d in vigentes.data["results"]] == [2]
    todas = cliente.get(
        "/api/v1/documentos-producto/", {"producto": str(producto.id), "versiones": "todas"}
    )
    assert todas.data["count"] == 2
    descarga = cliente.get(f"/api/v1/documentos-producto/{nueva.data['id']}/descargar/")
    assert descarga.status_code == 200
    assert b"".join(descarga.streaming_content) == b"%PDF-1.4 segunda"
    assert "manual-v2.pdf" in descarga["Content-Disposition"]


def test_un_enlace_no_se_versiona_ni_se_descarga(roles):
    documento = _crear_enlace(ProductoFactory())
    cliente = _cliente()

    nueva = cliente.post(
        f"/api/v1/documentos-producto/{documento.id}/nueva-version/",
        {"archivo": _pdf()},
        format="multipart",
    )
    descarga = cliente.get(f"/api/v1/documentos-producto/{documento.id}/descargar/")

    assert nueva.status_code == 400
    assert descarga.status_code == 404


def test_marcar_revisado_guarda_fecha_y_persona(roles):
    documento = _crear_enlace(ProductoFactory())
    pmo = crear_usuario_con_rol("PMO")

    respuesta = _cliente(usuario=pmo).post(
        f"/api/v1/documentos-producto/{documento.id}/marcar-revisado/"
    )

    assert respuesta.status_code == 200
    documento.refresh_from_db()
    assert documento.revisado_en == datetime.date.today()
    assert documento.revisado_por_id == pmo.id


def test_editar_no_cambia_el_archivo_ni_el_tipo(roles):
    producto = ProductoFactory()
    documento = _crear_enlace(producto, Tipo.MANUAL_TECNICO)

    respuesta = _cliente().patch(
        f"/api/v1/documentos-producto/{documento.id}/",
        {"titulo": "Nuevo título", "tipo": "OTRO"},
        format="json",
    )

    assert respuesta.status_code == 200
    documento.refresh_from_db()
    assert documento.titulo == "Nuevo título" and documento.tipo == Tipo.MANUAL_TECNICO


def test_permisos_leer_todos_crear_responsables_borrar_admin_y_pmo(roles):
    lider = crear_usuario_con_rol("LIDER")
    otro = crear_usuario_con_rol("LIDER")
    producto = ProductoFactory(lider_tecnico=lider)
    cuerpo = {
        "producto": str(producto.id),
        "tipo": "ADR",
        "titulo": "ADR-001",
        "enlace": "https://wiki.example/adr",
    }

    del_lider = _cliente(usuario=lider).post("/api/v1/documentos-producto/", cuerpo, format="json")
    de_otro = _cliente(usuario=otro).post("/api/v1/documentos-producto/", cuerpo, format="json")
    consulta = _cliente("CONSULTA")

    assert del_lider.status_code == 201
    assert de_otro.status_code == 403
    assert consulta.get("/api/v1/documentos-producto/").status_code == 200
    assert consulta.post("/api/v1/documentos-producto/", cuerpo, format="json").status_code == 403
    assert (
        _cliente(usuario=lider)
        .delete(f"/api/v1/documentos-producto/{del_lider.data['id']}/")
        .status_code
        == 403
    )
    assert (
        _cliente("PMO").delete(f"/api/v1/documentos-producto/{del_lider.data['id']}/").status_code
        == 204
    )


def test_la_api_de_documentacion_devuelve_la_lista_de_verificacion(roles):
    producto = ProductoFactory()
    _crear_enlace(producto, Tipo.MANUAL_OPERACION)

    respuesta = _cliente("CONSULTA").get(f"/api/v1/productos/{producto.id}/documentacion/")

    assert respuesta.status_code == 200
    assert respuesta.data["completitud"]["obligatorios_cumplidos"] == 1
    operacion = next(t for t in respuesta.data["tipos"] if t["tipo"] == "MANUAL_OPERACION")
    assert operacion["nivel"] == "obligatorio" and operacion["tiene_plantilla"] is True


def test_la_plantilla_se_baja_con_los_datos_del_producto(roles):
    lider = crear_usuario_con_rol("LIDER")
    producto = ProductoFactory(
        nombre="Portal", lider_tecnico=lider, proposito="Atender a los clientes", sla="L-V 8 a 5"
    )
    cliente = _cliente("CONSULTA")

    arquitectura = cliente.get(
        f"/api/v1/productos/{producto.id}/plantillas-documento/ARQUITECTURA_SOFTWARE/"
    )
    operacion = cliente.get(
        f"/api/v1/productos/{producto.id}/plantillas-documento/MANUAL_OPERACION/"
    )
    adr = cliente.get(f"/api/v1/productos/{producto.id}/plantillas-documento/ADR/")
    sin_plantilla = cliente.get(f"/api/v1/productos/{producto.id}/plantillas-documento/OTRO/")

    texto = arquitectura.content.decode()
    assert arquitectura.status_code == 200
    assert f"{producto.codigo} — Portal" in texto and "Atender a los clientes" in texto
    assert "C4" in texto and "arc42" in texto
    assert "[[" not in texto
    assert "L-V 8 a 5" in operacion.content.decode()
    assert "No escriba aquí claves" in operacion.content.decode()
    assert "Consecuencias" in adr.content.decode()
    assert ".md" in arquitectura["Content-Disposition"]
    assert sin_plantilla.status_code == 404


def test_ninguna_plantilla_deja_marcas_sin_reemplazar():
    from apps.productos.plantillas import PLANTILLAS, generar_plantilla

    producto = ProductoFactory()
    for tipo in PLANTILLAS:
        _, texto = generar_plantilla(tipo, producto, datetime.date(2026, 1, 1))
        assert "[[" not in texto, tipo
