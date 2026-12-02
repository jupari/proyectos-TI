import datetime

import pytest
from rest_framework.test import APIClient

from apps.productos.models import Acceso, Instalacion
from apps.productos.services import (
    ALERTA_POR_VENCER,
    ALERTA_SIN_RESPONSABLE,
    ALERTA_SIN_ROTAR,
    ALERTA_VENCIDO,
    alertas_de_acceso,
    parece_contener_un_secreto,
)
from conftest import crear_usuario_con_rol

from .factories import ProductoFactory

pytestmark = pytest.mark.django_db

HOY = datetime.date(2026, 6, 15)


def _cliente(rol="PMO", usuario=None):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario or crear_usuario_con_rol(rol))
    return cliente


def _instalacion(producto):
    return Instalacion.objects.create(
        producto=producto, ambiente="PRODUCCION", alojamiento="NUBE", proveedor="Render"
    )


def _acceso(instalacion, **extra):
    datos = {
        "instalacion": instalacion,
        "tipo": "BASE_DATOS",
        "usuario": "svc_portal",
        "donde_vive_la_clave": "Bitwarden · Portal PROD · base de datos",
        **extra,
    }
    return Acceso.objects.create(**datos)


def _cuerpo(instalacion, **extra):
    return {
        "instalacion": str(instalacion.id),
        "tipo": "SERVIDOR",
        "usuario": "deploy",
        "donde_vive_la_clave": "Bitwarden · Portal PROD · servidor",
        **extra,
    }


# --- Alertas --------------------------------------------------------------------------


def test_un_acceso_al_dia_no_tiene_alertas():
    acceso = Acceso(
        usuario="x",
        donde_vive_la_clave="y",
        ultima_rotacion=HOY - datetime.timedelta(days=30),
        vence_en=HOY + datetime.timedelta(days=200),
        responsable_id=1,
    )

    assert alertas_de_acceso(acceso, HOY) == []


@pytest.mark.parametrize(
    ("vence_en", "esperada"),
    [
        (HOY - datetime.timedelta(days=1), ALERTA_VENCIDO),
        (HOY, ALERTA_POR_VENCER),
        (HOY + datetime.timedelta(days=30), ALERTA_POR_VENCER),
    ],
)
def test_vencido_y_por_vencer(vence_en, esperada):
    acceso = Acceso(
        usuario="x",
        donde_vive_la_clave="y",
        ultima_rotacion=HOY,
        vence_en=vence_en,
        responsable_id=1,
    )

    assert alertas_de_acceso(acceso, HOY) == [esperada]


def test_sin_rotar_cuando_no_hay_fecha_o_pasa_de_un_ano():
    base = {"usuario": "x", "donde_vive_la_clave": "y", "responsable_id": 1}

    sin_fecha = Acceso(**base)
    antigua = Acceso(**base, ultima_rotacion=HOY - datetime.timedelta(days=366))
    justa = Acceso(**base, ultima_rotacion=HOY - datetime.timedelta(days=365))

    assert ALERTA_SIN_ROTAR in alertas_de_acceso(sin_fecha, HOY)
    assert ALERTA_SIN_ROTAR in alertas_de_acceso(antigua, HOY)
    assert alertas_de_acceso(justa, HOY) == []


def test_sin_responsable_se_avisa():
    acceso = Acceso(usuario="x", donde_vive_la_clave="y", ultima_rotacion=HOY)

    assert alertas_de_acceso(acceso, HOY) == [ALERTA_SIN_RESPONSABLE]


# --- Guarda contra claves -----------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "clave: Abc12345",
        "Contraseña = Pa$$w0rd",
        "password: hunter2",
        "token=ghp_abcdef123456",
        "API KEY: sk-12345",
        "secreto: xyz",
    ],
)
def test_detecta_texto_que_parece_una_clave(texto):
    assert parece_contener_un_secreto(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "Bitwarden · Portal PROD · base de datos",
        "1Password, bóveda Infra, elemento «Portal PROD»",
        "La clave está en el gestor de contraseñas del equipo",
        "Key Vault kv-portal / secreto db-principal",
        "",
    ],
)
def test_no_marca_la_descripcion_de_donde_esta(texto):
    assert not parece_contener_un_secreto(texto)


def test_la_api_rechaza_una_clave_escrita_donde_va_la_ubicacion(roles):
    instalacion = _instalacion(ProductoFactory())

    respuesta = _cliente().post(
        "/api/v1/accesos/",
        _cuerpo(instalacion, donde_vive_la_clave="clave: Abc12345"),
        format="json",
    )

    assert respuesta.status_code == 400
    assert "Parece que escribió una clave" in str(respuesta.data)
    assert not Acceso.objects.exists()


def test_la_instalacion_tampoco_acepta_una_clave_en_como_llegar(roles):
    producto = ProductoFactory()

    respuesta = _cliente().post(
        "/api/v1/instalaciones/",
        {
            "producto": str(producto.id),
            "ambiente": "PRODUCCION",
            "alojamiento": "NUBE",
            "acceso_como_llegar": "VPN con usuario ana y password: 1234",
        },
        format="json",
    )

    assert respuesta.status_code == 400


def test_el_modelo_y_la_api_no_tienen_campo_de_clave(roles):
    campos = {f.name for f in Acceso._meta.get_fields()}
    instalacion = _instalacion(ProductoFactory())
    acceso = _acceso(instalacion)

    respuesta = _cliente().get(f"/api/v1/accesos/{acceso.id}/")

    prohibidos = {"clave", "contrasena", "contraseña", "password", "secreto", "token"}
    assert not (campos & prohibidos)
    assert not (set(respuesta.data) & prohibidos)


# --- API ----------------------------------------------------------------------------------


def test_se_crea_un_acceso_con_sus_alertas_y_el_producto(roles):
    producto = ProductoFactory()
    instalacion = _instalacion(producto)

    respuesta = _cliente().post(
        "/api/v1/accesos/",
        _cuerpo(instalacion, ultima_rotacion="2020-01-01", vence_en="2021-01-01"),
        format="json",
    )

    assert respuesta.status_code == 201
    assert respuesta.data["producto"] == str(producto.id)
    assert respuesta.data["instalacion_etiqueta"] == "Producción"
    assert set(respuesta.data["alertas"]) == {
        ALERTA_VENCIDO,
        ALERTA_SIN_ROTAR,
        ALERTA_SIN_RESPONSABLE,
    }


def test_se_filtran_los_accesos_por_producto(roles):
    uno, dos = ProductoFactory(), ProductoFactory()
    _acceso(_instalacion(uno))
    _acceso(_instalacion(dos), usuario="otro")

    lista = _cliente().get("/api/v1/accesos/", {"producto": str(uno.id)})

    assert lista.data["count"] == 1


def test_solo_ven_los_accesos_admin_pmo_y_los_responsables_del_producto(roles):
    lider = crear_usuario_con_rol("LIDER")
    ajeno = crear_usuario_con_rol("LIDER")
    propio, otro = ProductoFactory(lider_tecnico=lider), ProductoFactory()
    acceso_propio = _acceso(_instalacion(propio))
    _acceso(_instalacion(otro), usuario="otro")

    del_lider = _cliente(usuario=lider).get("/api/v1/accesos/")
    del_ajeno = _cliente(usuario=ajeno).get("/api/v1/accesos/")
    de_consulta = _cliente("CONSULTA").get("/api/v1/accesos/")
    de_admin = _cliente("ADMIN").get("/api/v1/accesos/")
    detalle_ajeno = _cliente(usuario=ajeno).get(f"/api/v1/accesos/{acceso_propio.id}/")

    assert [a["id"] for a in del_lider.data["results"]] == [str(acceso_propio.id)]
    assert del_ajeno.data["count"] == 0
    assert de_consulta.data["count"] == 0
    assert de_admin.data["count"] == 2
    assert detalle_ajeno.status_code == 404


def test_crean_los_responsables_y_borran_solo_admin_y_pmo(roles):
    lider = crear_usuario_con_rol("LIDER")
    ajeno = crear_usuario_con_rol("LIDER")
    instalacion = _instalacion(ProductoFactory(lider_tecnico=lider))

    del_lider = _cliente(usuario=lider).post(
        "/api/v1/accesos/", _cuerpo(instalacion), format="json"
    )
    del_ajeno = _cliente(usuario=ajeno).post(
        "/api/v1/accesos/", _cuerpo(instalacion), format="json"
    )

    assert del_lider.status_code == 201
    assert del_ajeno.status_code == 403
    assert (
        _cliente("CONSULTA")
        .post("/api/v1/accesos/", _cuerpo(instalacion), format="json")
        .status_code
        == 403
    )
    assert _cliente("PMO").delete(f"/api/v1/accesos/{del_lider.data['id']}/").status_code == 204


def test_un_responsable_no_puede_borrar_un_acceso(roles):
    lider = crear_usuario_con_rol("LIDER")
    acceso = _acceso(_instalacion(ProductoFactory(lider_tecnico=lider)))

    respuesta = _cliente(usuario=lider).delete(f"/api/v1/accesos/{acceso.id}/")

    assert respuesta.status_code == 403
    assert Acceso.objects.filter(pk=acceso.pk, activo=True).exists()


def test_el_resumen_de_alertas_cuenta_por_producto_y_respeta_el_alcance(roles):
    lider = crear_usuario_con_rol("LIDER")
    propio = ProductoFactory(lider_tecnico=lider, nombre="Portal")
    otro = ProductoFactory(nombre="Facturación")
    hoy = datetime.date.today()
    _acceso(_instalacion(propio), vence_en=hoy - datetime.timedelta(days=5), ultima_rotacion=hoy)
    _acceso(_instalacion(propio), usuario="b")  # sin rotar y sin responsable
    _acceso(_instalacion(otro), usuario="c")
    al_dia = _acceso(_instalacion(propio), usuario="d", ultima_rotacion=hoy)
    al_dia.responsable = lider
    al_dia.save()

    admin = _cliente("ADMIN").get("/api/v1/accesos/alertas/")
    del_lider = _cliente(usuario=lider).get("/api/v1/accesos/alertas/")

    assert admin.data["total"] == 3
    assert {p["nombre"]: p["accesos"] for p in admin.data["productos"]} == {
        "Portal": 2,
        "Facturación": 1,
    }
    assert del_lider.data["total"] == 2
    assert del_lider.data["productos"][0]["nombre"] == "Portal"
    assert del_lider.data["por_alerta"][ALERTA_VENCIDO] == 1
