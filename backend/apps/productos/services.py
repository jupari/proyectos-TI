import datetime
import re

from django.db import IntegrityError, transaction

from apps.core.choices import CicloVidaProducto, EstadoProyecto
from apps.core.exceptions import ErrorConflicto

from .models import Producto

INTENTOS_CODIGO = 5


def generar_codigo_producto():
    """`PRD-<secuencia de 4 dígitos>`, con bloqueo de fila sobre el último."""
    with transaction.atomic():
        ultimo = (
            Producto.objects.select_for_update()
            .filter(codigo__startswith="PRD-")
            .order_by("-codigo")
            .first()
        )
        siguiente = int(ultimo.codigo.rsplit("-", 1)[-1]) + 1 if ultimo else 1
        return f"PRD-{siguiente:04d}"


def crear_producto(**datos):
    """Crea un producto con código generado; reintenta si dos creaciones chocan."""
    for intento in range(INTENTOS_CODIGO):
        try:
            with transaction.atomic():
                return Producto.objects.create(codigo=generar_codigo_producto(), **datos)
        except IntegrityError:
            if intento == INTENTOS_CODIGO - 1:
                raise
    raise AssertionError("inalcanzable")  # pragma: no cover


def _ciclo_de_vida_para(proyecto):
    if proyecto.estado == EstadoProyecto.PRODUCCION_SOPORTE:
        if proyecto.en_soporte and not proyecto.en_produccion:
            return CicloVidaProducto.SOPORTE
        return CicloVidaProducto.PRODUCCION
    return CicloVidaProducto.EN_DESARROLLO


@transaction.atomic
def crear_producto_desde_proyecto(proyecto):
    """El producto que deja el proyecto, con lo que el proyecto ya sabe, y lo enlaza."""
    if proyecto.producto_id:
        raise ErrorConflicto("El proyecto ya tiene un producto asociado.")
    producto = crear_producto(
        nombre=proyecto.nombre,
        descripcion=proyecto.descripcion,
        proposito=proyecto.objetivo,
        ciclo_vida=_ciclo_de_vida_para(proyecto),
        area=proyecto.area_solicitante,
        propietario=proyecto.gerente,
        lider_tecnico=proyecto.lider_tecnico,
    )
    proyecto.producto = producto
    proyecto.save(update_fields=["producto", "actualizado_en"])
    return producto


def sincronizar_version_actual(producto):
    """`Producto.version_actual` pasa a ser la última versión publicada (por fecha), cuando el
    producto tiene versiones registradas; sin versiones se respeta lo que se haya escrito a mano.
    Usa `update()`: es un dato derivado, no una edición que deba llenar la bitácora."""
    from .models import VersionProducto

    ultima = (
        VersionProducto.objects.filter(producto=producto, activo=True)
        .order_by("-fecha", "-creado_en")
        .first()
    )
    if ultima is not None and producto.version_actual != ultima.version:
        Producto.objects.filter(pk=producto.pk).update(version_actual=ultima.version)
        producto.version_actual = ultima.version


# --- Accesos (fase 16, parte 5) -------------------------------------------------------

DIAS_AVISO_VENCIMIENTO = 30
DIAS_SIN_ROTAR = 365

ALERTA_VENCIDO = "vencido"
ALERTA_POR_VENCER = "por_vencer"
ALERTA_SIN_ROTAR = "sin_rotar"
ALERTA_SIN_RESPONSABLE = "sin_responsable"

# «clave: abc», «password=abc», «contraseña : abc», «token: abc»… (la palabra sola no es un secreto)
_PARECE_SECRETO = re.compile(
    r"(contrase(?:ñ|n)a|clave|password|passwd|pwd|token|secret(?:o)?|api[_ -]?key)\s*[:=]\s*\S+",
    re.IGNORECASE,
)


def parece_contener_un_secreto(texto):
    """Heurística barata para frenar el error más común: escribir la clave en lugar de dónde está.
    No reemplaza el cuidado de quien escribe; solo evita el descuido evidente."""
    return bool(texto and _PARECE_SECRETO.search(texto))


def alertas_de_acceso(acceso, hoy=None):
    hoy = hoy or datetime.date.today()
    alertas = []
    if acceso.vence_en is not None:
        dias = (acceso.vence_en - hoy).days
        if dias < 0:
            alertas.append(ALERTA_VENCIDO)
        elif dias <= DIAS_AVISO_VENCIMIENTO:
            alertas.append(ALERTA_POR_VENCER)
    rotacion = acceso.ultima_rotacion
    if rotacion is None or (hoy - rotacion).days > DIAS_SIN_ROTAR:
        alertas.append(ALERTA_SIN_ROTAR)
    if acceso.responsable_id is None:
        alertas.append(ALERTA_SIN_RESPONSABLE)
    return alertas
