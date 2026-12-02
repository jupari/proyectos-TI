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


# --- Cierre de proyecto y migración de lo existente (fase 16, parte 6) ----------------------------


def hoja_de_vida_pendiente(proyecto, estado_nuevo):
    """Lo que le falta a la hoja de vida para el estado al que se va a pasar el proyecto.

    - `CERRADO`: tener un producto y sus documentos obligatorios.
    - `PRODUCCION_SOPORTE`: lo anterior, más una instalación, un propietario y un contacto."""
    from .documentacion import lista_de_verificacion

    pendientes = []
    producto = proyecto.producto
    if producto is None:
        pendientes.append(
            "El proyecto no tiene un producto asociado: créelo desde la ficha del proyecto."
        )
        return pendientes

    faltantes = lista_de_verificacion(producto)["completitud"]["faltantes"]
    if faltantes:
        pendientes.append(f"Faltan documentos obligatorios: {', '.join(faltantes)}.")
    if estado_nuevo == EstadoProyecto.PRODUCCION_SOPORTE:
        if not producto.instalaciones.filter(activo=True).exists():
            pendientes.append("El producto no tiene registrada ninguna instalación.")
        if producto.propietario_id is None:
            pendientes.append("El producto no tiene propietario.")
        if not producto.contactos.filter(activo=True).exists():
            pendientes.append("El producto no tiene contactos de soporte.")
    return pendientes


def alinear_proyectos_con_ciclo_vida(producto):
    """Los indicadores `en_produccion` y `en_soporte` de los proyectos que ya están en producción y
    soporte siguen el ciclo de vida del producto. Solo se encienden (puede estar en ambas);
    se usa `update()` porque es un dato derivado."""
    from apps.proyectos.models import Proyecto

    cambios = {}
    if producto.ciclo_vida == CicloVidaProducto.PRODUCCION:
        cambios["en_produccion"] = True
    elif producto.ciclo_vida == CicloVidaProducto.SOPORTE:
        cambios["en_soporte"] = True
    if cambios:
        Proyecto.objects.filter(
            producto=producto, activo=True, estado=EstadoProyecto.PRODUCCION_SOPORTE
        ).update(**cambios)


def proyectos_candidatos_a_producto(incluir_cerrados=False):
    """Proyectos que ya viven en producción o soporte y aún no tienen producto."""
    from django.db.models import Q

    from apps.proyectos.models import Proyecto

    criterio = (
        Q(estado=EstadoProyecto.PRODUCCION_SOPORTE) | Q(en_produccion=True) | Q(en_soporte=True)
    )
    if incluir_cerrados:
        criterio |= Q(estado=EstadoProyecto.CERRADO)
    return (
        Proyecto.objects.filter(activo=True, producto__isnull=True)
        .filter(criterio)
        .select_related("gerente", "area_solicitante")
        .order_by("codigo")
    )


def crear_productos_desde_proyectos(proyectos):
    """Crea el producto de cada proyecto (los que ya tengan uno se omiten). Devuelve
    `(creados, omitidos)` con las filas ya listas para mostrar."""
    creados, omitidos = [], []
    for proyecto in proyectos:
        if proyecto.producto_id:
            omitidos.append({"proyecto": proyecto.codigo, "motivo": "ya tiene producto"})
            continue
        producto = crear_producto_desde_proyecto(proyecto)
        creados.append({"proyecto": proyecto.codigo, "producto": producto.codigo})
    return creados, omitidos


def productos_con_documentacion_incompleta():
    """Ids de los productos en producción o soporte con algún documento obligatorio sin cargar."""
    from .documentacion import NIVEL_POR_TIPO, OBLIGATORIO
    from .models import DocumentoProducto

    obligatorios = {t.value for t, nivel in NIVEL_POR_TIPO.items() if nivel == OBLIGATORIO}
    cubiertos = {}
    for producto_id, tipo in DocumentoProducto.objects.filter(
        activo=True, es_version_vigente=True, tipo__in=obligatorios
    ).values_list("producto_id", "tipo"):
        cubiertos.setdefault(producto_id, set()).add(tipo)
    en_operacion = Producto.objects.filter(
        activo=True, ciclo_vida__in=[CicloVidaProducto.PRODUCCION, CicloVidaProducto.SOPORTE]
    ).values_list("id", flat=True)
    return [pid for pid in en_operacion if len(cubiertos.get(pid, ())) < len(obligatorios)]
