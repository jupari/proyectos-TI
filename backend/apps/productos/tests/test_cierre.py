import datetime
from io import StringIO

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.core.choices import (
    CicloVidaProducto,
    EstadoProyecto,
)
from apps.core.choices import (
    TipoDocumentoProducto as Tipo,
)
from apps.productos.models import (
    ContactoProducto,
    DocumentoProducto,
    Instalacion,
    Producto,
)
from apps.productos.services import (
    hoja_de_vida_pendiente,
    proyectos_candidatos_a_producto,
)
from apps.proyectos.models import Proyecto
from apps.proyectos.tests.factories import ProyectoFactory
from apps.seguimiento.models import Seguimiento  # noqa: F401  (asegura el registro de modelos)
from conftest import crear_usuario_con_rol

from .factories import ProductoFactory

pytestmark = pytest.mark.django_db

OBLIGATORIOS = [
    Tipo.MANUAL_TECNICO,
    Tipo.ARQUITECTURA_SOFTWARE,
    Tipo.ARQUITECTURA_INFRAESTRUCTURA,
    Tipo.MANUAL_DESPLIEGUE,
    Tipo.MANUAL_OPERACION,
]


def _cliente(rol="PMO", usuario=None):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario or crear_usuario_con_rol(rol))
    return cliente


def _documentar(producto, tipos=OBLIGATORIOS):
    for tipo in tipos:
        DocumentoProducto.objects.create(
            producto=producto, tipo=tipo, titulo=str(tipo), enlace="https://wiki.example/x"
        )


def _proyecto_listo_para_cerrar(**extra):
    return ProyectoFactory(
        estado=EstadoProyecto.EJECUCION,
        fecha_fin_real=datetime.date(2026, 6, 1),
        **extra,
    )


# --- Pendientes de la hoja de vida ----------------------------------------------------------


def test_sin_producto_el_pendiente_es_crearlo():
    proyecto = ProyectoFactory()

    pendientes = hoja_de_vida_pendiente(proyecto, EstadoProyecto.CERRADO)

    assert len(pendientes) == 1 and "no tiene un producto" in pendientes[0]


def test_con_producto_pide_los_documentos_obligatorios_que_faltan():
    producto = ProductoFactory()
    _documentar(producto, [Tipo.MANUAL_TECNICO])
    proyecto = ProyectoFactory(producto=producto)

    pendientes = hoja_de_vida_pendiente(proyecto, EstadoProyecto.CERRADO)

    assert len(pendientes) == 1
    assert "Manual de despliegue" in pendientes[0]
    assert "Manual técnico" not in pendientes[0]


def test_con_todo_documentado_no_hay_pendientes_para_cerrar():
    producto = ProductoFactory()
    _documentar(producto)

    assert hoja_de_vida_pendiente(ProyectoFactory(producto=producto), EstadoProyecto.CERRADO) == []


def test_pasar_a_produccion_y_soporte_pide_ademas_instalacion_propietario_y_contacto(roles):
    producto = ProductoFactory(propietario=None)
    _documentar(producto)
    proyecto = ProyectoFactory(producto=producto)

    antes = hoja_de_vida_pendiente(proyecto, EstadoProyecto.PRODUCCION_SOPORTE)
    Instalacion.objects.create(producto=producto, ambiente="PRODUCCION", alojamiento="NUBE")
    ContactoProducto.objects.create(producto=producto, rol="Soporte", nombre="Ana")
    producto.propietario = crear_usuario_con_rol("PMO")
    producto.save()
    despues = hoja_de_vida_pendiente(proyecto, EstadoProyecto.PRODUCCION_SOPORTE)

    assert len(antes) == 3
    assert despues == []


# --- Cierre: primero avisa, luego bloquea -------------------------------------------------------


def test_por_defecto_cerrar_sin_hoja_de_vida_solo_avisa_y_queda_en_la_bitacora(roles):
    proyecto = _proyecto_listo_para_cerrar()

    respuesta = _cliente().post(
        f"/api/v1/proyectos/{proyecto.id}/cambiar-estado/",
        {"estado": "CERRADO", "observacion": "Entregado"},
        format="json",
    )

    assert respuesta.status_code == 200
    assert respuesta.data["estado"] == "CERRADO"
    assert "no tiene un producto" in respuesta.data["hoja_de_vida_pendiente"][0]
    from apps.expediente.models import EntradaBitacora

    evento = EntradaBitacora.objects.filter(
        entidad_id=proyecto.id, tipo_evento="CAMBIO_ESTADO"
    ).get()
    assert evento.datos_despues["hoja_de_vida_pendiente"]


def test_con_la_hoja_de_vida_completa_no_hay_avisos(roles):
    producto = ProductoFactory()
    _documentar(producto)
    proyecto = _proyecto_listo_para_cerrar(producto=producto)

    respuesta = _cliente().post(
        f"/api/v1/proyectos/{proyecto.id}/cambiar-estado/",
        {"estado": "CERRADO", "observacion": "Entregado"},
        format="json",
    )

    assert respuesta.status_code == 200 and respuesta.data["hoja_de_vida_pendiente"] == []


def test_con_el_bloqueo_activo_no_se_cierra_sin_justificar(roles, settings):
    settings.HOJA_DE_VIDA_BLOQUEA_CIERRE = True
    proyecto = _proyecto_listo_para_cerrar()

    sin = _cliente().post(
        f"/api/v1/proyectos/{proyecto.id}/cambiar-estado/",
        {"estado": "CERRADO", "observacion": "Entregado"},
        format="json",
    )

    assert sin.status_code == 422
    assert "hoja_de_vida" in str(sin.data)
    proyecto.refresh_from_db()
    assert proyecto.estado == EstadoProyecto.EJECUCION


def test_con_el_bloqueo_activo_admin_y_pmo_justifican_y_los_demas_no(roles, settings):
    settings.HOJA_DE_VIDA_BLOQUEA_CIERRE = True
    justificado = _proyecto_listo_para_cerrar()
    de_lider = _proyecto_listo_para_cerrar()
    lider = crear_usuario_con_rol("LIDER")
    de_lider.gerente = lider
    de_lider.save()
    cuerpo = {
        "estado": "CERRADO",
        "observacion": "Entregado",
        "justificacion_hoja_de_vida": "El producto se documenta en el trimestre siguiente",
    }

    pmo = _cliente().post(
        f"/api/v1/proyectos/{justificado.id}/cambiar-estado/", cuerpo, format="json"
    )
    del_lider = _cliente(usuario=lider).post(
        f"/api/v1/proyectos/{de_lider.id}/cambiar-estado/", cuerpo, format="json"
    )

    assert pmo.status_code == 200
    from apps.expediente.models import EntradaBitacora

    evento = EntradaBitacora.objects.filter(
        entidad_id=justificado.id, tipo_evento="CAMBIO_ESTADO"
    ).get()
    assert "trimestre" in evento.datos_despues["justificacion_hoja_de_vida"]
    assert del_lider.status_code == 422
    assert "Solo ADMIN o PMO" in str(del_lider.data)


def test_con_el_bloqueo_activo_y_la_hoja_completa_se_cierra_sin_justificar(roles, settings):
    settings.HOJA_DE_VIDA_BLOQUEA_CIERRE = True
    producto = ProductoFactory()
    _documentar(producto)
    proyecto = _proyecto_listo_para_cerrar(producto=producto)

    respuesta = _cliente().post(
        f"/api/v1/proyectos/{proyecto.id}/cambiar-estado/",
        {"estado": "CERRADO", "observacion": "Entregado"},
        format="json",
    )

    assert respuesta.status_code == 200


def test_otros_cambios_de_estado_no_se_revisan(roles, settings):
    settings.HOJA_DE_VIDA_BLOQUEA_CIERRE = True
    proyecto = ProyectoFactory(estado=EstadoProyecto.EJECUCION)

    respuesta = _cliente().post(
        f"/api/v1/proyectos/{proyecto.id}/cambiar-estado/",
        {"estado": "SUSPENDIDO", "observacion": "Pausa"},
        format="json",
    )

    assert respuesta.status_code == 200 and respuesta.data["hoja_de_vida_pendiente"] == []


def test_el_pre_chequeo_dice_que_falta_si_bloquea_y_quien_puede_justificar(roles, settings):
    lider = crear_usuario_con_rol("LIDER")
    proyecto = ProyectoFactory(gerente=lider)
    url = f"/api/v1/proyectos/{proyecto.id}/hoja-de-vida-cierre/"

    apagado = _cliente("PMO").get(url, {"estado_nuevo": "CERRADO"})
    settings.HOJA_DE_VIDA_BLOQUEA_CIERRE = True
    encendido = _cliente("PMO").get(url, {"estado_nuevo": "CERRADO"})
    del_gerente = _cliente(usuario=lider).get(url, {"estado_nuevo": "CERRADO"})
    otro_estado = _cliente("PMO").get(url, {"estado_nuevo": "SUSPENDIDO"})

    assert apagado.data["bloquea"] is False and apagado.data["pendientes"]
    assert encendido.data["bloquea"] is True and encendido.data["puede_justificar"] is True
    assert del_gerente.data["puede_justificar"] is False
    assert otro_estado.data["pendientes"] == []


# --- El ciclo de vida del producto alimenta los indicadores del proyecto -----------------


def test_pasar_el_producto_a_soporte_enciende_el_indicador_del_proyecto(roles):
    producto = ProductoFactory(ciclo_vida=CicloVidaProducto.EN_DESARROLLO)
    en_produccion = ProyectoFactory(producto=producto, estado=EstadoProyecto.PRODUCCION_SOPORTE)
    en_ejecucion = ProyectoFactory(producto=producto, estado=EstadoProyecto.EJECUCION)

    _cliente().patch(f"/api/v1/productos/{producto.id}/", {"ciclo_vida": "SOPORTE"}, format="json")
    _cliente().patch(
        f"/api/v1/productos/{producto.id}/", {"ciclo_vida": "PRODUCCION"}, format="json"
    )

    en_produccion.refresh_from_db()
    en_ejecucion.refresh_from_db()
    assert en_produccion.en_soporte is True and en_produccion.en_produccion is True
    assert en_ejecucion.en_soporte is False and en_ejecucion.en_produccion is False


# --- Migración de lo existente ----------------------------------------------------------


def test_los_candidatos_son_los_proyectos_en_produccion_o_soporte_sin_producto():
    a = ProyectoFactory(estado=EstadoProyecto.PRODUCCION_SOPORTE)
    b = ProyectoFactory(estado=EstadoProyecto.EJECUCION, en_soporte=True)
    cerrado = ProyectoFactory(estado=EstadoProyecto.CERRADO)
    ProyectoFactory(estado=EstadoProyecto.EJECUCION)
    ProyectoFactory(estado=EstadoProyecto.PRODUCCION_SOPORTE, producto=ProductoFactory())

    assert {p.id for p in proyectos_candidatos_a_producto()} == {a.id, b.id}
    assert cerrado.id in {p.id for p in proyectos_candidatos_a_producto(incluir_cerrados=True)}


def test_la_api_lista_los_candidatos_y_crea_sus_productos(roles):
    a = ProyectoFactory(estado=EstadoProyecto.PRODUCCION_SOPORTE, nombre="Portal")
    b = ProyectoFactory(estado=EstadoProyecto.PRODUCCION_SOPORTE, nombre="Facturación")
    cliente = _cliente("PMO")

    lista = cliente.get("/api/v1/productos/candidatos-desde-proyectos/")
    creado = cliente.post(
        "/api/v1/productos/crear-desde-proyectos/", {"proyectos": [str(a.id)]}, format="json"
    )
    repetido = cliente.post(
        "/api/v1/productos/crear-desde-proyectos/", {"proyectos": [str(a.id)]}, format="json"
    )

    assert {f["codigo"] for f in lista.data} == {a.codigo, b.codigo}
    assert creado.data["creados"] == [{"proyecto": a.codigo, "producto": "PRD-0001"}]
    assert repetido.data["omitidos"][0]["motivo"] == "ya tiene producto"
    assert Producto.objects.count() == 1
    assert Proyecto.objects.get(pk=b.id).producto_id is None


def test_solo_admin_y_pmo_usan_la_migracion(roles):
    proyecto = ProyectoFactory(estado=EstadoProyecto.PRODUCCION_SOPORTE)
    lider = _cliente("LIDER")

    assert lider.get("/api/v1/productos/candidatos-desde-proyectos/").status_code == 403
    assert (
        lider.post(
            "/api/v1/productos/crear-desde-proyectos/",
            {"proyectos": [str(proyecto.id)]},
            format="json",
        ).status_code
        == 403
    )
    assert (
        _cliente("PMO")
        .post("/api/v1/productos/crear-desde-proyectos/", {}, format="json")
        .status_code
        == 400
    )


def test_el_comando_solo_lista_y_con_crear_crea():
    proyecto = ProyectoFactory(estado=EstadoProyecto.PRODUCCION_SOPORTE, nombre="Portal")

    salida = StringIO()
    call_command("proponer_productos", stdout=salida)
    assert proyecto.codigo in salida.getvalue()
    assert Producto.objects.count() == 0

    call_command("proponer_productos", "--crear", stdout=StringIO())
    proyecto.refresh_from_db()
    assert Producto.objects.count() == 1 and proyecto.producto_id is not None


# --- Cifras y filtro de documentación incompleta ----------------------------------------


def test_el_resumen_y_el_filtro_de_documentacion_incompleta(roles):
    completo = ProductoFactory(ciclo_vida=CicloVidaProducto.PRODUCCION)
    _documentar(completo)
    incompleto = ProductoFactory(ciclo_vida=CicloVidaProducto.SOPORTE)
    _documentar(incompleto, [Tipo.MANUAL_TECNICO])
    ProductoFactory(ciclo_vida=CicloVidaProducto.EN_DESARROLLO)  # aún no está en operación
    ProyectoFactory(estado=EstadoProyecto.PRODUCCION_SOPORTE)
    cliente = _cliente("CONSULTA")

    resumen = cliente.get("/api/v1/productos/resumen/")
    filtrado = cliente.get("/api/v1/productos/", {"documentacion_incompleta": "true"})

    assert resumen.data == {
        "en_operacion": 2,
        "documentacion_incompleta": 1,
        "proyectos_sin_producto": 1,
    }
    assert [p["id"] for p in filtrado.data["results"]] == [str(incompleto.id)]
