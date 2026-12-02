"""Documentación de la hoja de vida: lista de verificación, subida y versionado
(docs/plan/fase-16-hoja-de-vida-producto.md, fase 3)."""

import datetime

from django.db import transaction
from django.db.models import Max

from apps.core.choices import TipoDocumentoProducto as Tipo
from apps.core.choices import TipoEvento
from apps.core.services import registrar_evento
from apps.expediente.services import calcular_hash_sha256, sanear_nombre_original

from .models import DocumentoProducto
from .plantillas import tiene_plantilla

DIAS_PARA_REVISAR = 365

OBLIGATORIO = "obligatorio"
RECOMENDADO = "recomendado"
OPCIONAL = "opcional"

# Qué se espera de un producto en producción. Lo obligatorio es lo mínimo para que otro equipo
# pueda entenderlo, desplegarlo y operarlo.
NIVEL_POR_TIPO = {
    Tipo.MANUAL_TECNICO: OBLIGATORIO,
    Tipo.ARQUITECTURA_SOFTWARE: OBLIGATORIO,
    Tipo.ARQUITECTURA_INFRAESTRUCTURA: OBLIGATORIO,
    Tipo.MANUAL_DESPLIEGUE: OBLIGATORIO,
    Tipo.MANUAL_OPERACION: OBLIGATORIO,
    Tipo.MANUAL_USUARIO: RECOMENDADO,
    Tipo.ADR: RECOMENDADO,
    Tipo.API_MODELO_DATOS: RECOMENDADO,
    Tipo.PLAN_PRUEBAS: RECOMENDADO,
    Tipo.ACTA_ENTREGA: RECOMENDADO,
    Tipo.SEGURIDAD: OPCIONAL,
}


def esta_desactualizado(documento, hoy):
    """Sin revisar en más de un año (cuenta la revisión, o si no hay, la carga)."""
    base = documento.revisado_en or documento.creado_en.date()
    return (hoy - base).days > DIAS_PARA_REVISAR


def _datos_documento(documento, hoy):
    return {
        "id": str(documento.id),
        "titulo": documento.titulo,
        "descripcion": documento.descripcion,
        "enlace": documento.enlace,
        "tiene_archivo": bool(documento.archivo),
        "nombre_original": documento.nombre_original,
        "tamano_bytes": documento.tamano_bytes,
        "version": documento.version,
        "revisado_en": documento.revisado_en.isoformat() if documento.revisado_en else None,
        "revisado_por_nombre": (
            documento.revisado_por.nombre_completo if documento.revisado_por else None
        ),
        "desactualizado": esta_desactualizado(documento, hoy),
        "creado_en": documento.creado_en.isoformat(),
    }


def lista_de_verificacion(producto, hoy=None):
    """Por cada tipo de documento: qué se espera, qué hay y si cumple. `completitud` cuenta
    solo los obligatorios."""
    hoy = hoy or datetime.date.today()
    vigentes = (
        DocumentoProducto.objects.filter(activo=True, es_version_vigente=True, producto=producto)
        .select_related("revisado_por")
        .order_by("-creado_en")
    )
    por_tipo = {}
    for documento in vigentes:
        por_tipo.setdefault(documento.tipo, []).append(documento)

    tipos = []
    for tipo in Tipo:
        documentos = por_tipo.get(tipo.value, [])
        nivel = NIVEL_POR_TIPO.get(tipo, OPCIONAL)
        if tipo == Tipo.OTRO and not documentos:
            continue
        tipos.append(
            {
                "tipo": tipo.value,
                "etiqueta": tipo.label,
                "nivel": nivel,
                "tiene_plantilla": tiene_plantilla(tipo),
                "cumplido": bool(documentos),
                "documentos": [_datos_documento(d, hoy) for d in documentos],
            }
        )

    obligatorios = [t for t in tipos if t["nivel"] == OBLIGATORIO]
    cumplidos = sum(1 for t in obligatorios if t["cumplido"])
    desactualizados = sum(1 for t in tipos for d in t["documentos"] if d["desactualizado"])
    return {
        "tipos": tipos,
        "completitud": {
            "obligatorios_total": len(obligatorios),
            "obligatorios_cumplidos": cumplidos,
            "porcentaje": round(cumplidos / len(obligatorios) * 100) if obligatorios else 100,
            "faltantes": [t["etiqueta"] for t in obligatorios if not t["cumplido"]],
            "desactualizados": desactualizados,
        },
    }


@transaction.atomic
def guardar_documento_producto(datos, usuario):
    """`datos` ya pasó por el serializador (extensión, tamaño y que haya archivo o enlace)."""
    archivo = datos.get("archivo")
    if archivo:
        datos = {
            **datos,
            "nombre_original": sanear_nombre_original(archivo.name),
            "mime": getattr(archivo, "content_type", "") or "",
            "tamano_bytes": archivo.size,
            "hash_sha256": calcular_hash_sha256(archivo),
        }
    documento = DocumentoProducto.objects.create(**datos)
    registrar_evento(
        tipo_evento=TipoEvento.CARGA_DOCUMENTO,
        entidad="DocumentoProducto",
        entidad_id=documento.id,
        descripcion=f"Se cargó «{documento.titulo}» en el producto {documento.producto.codigo}.",
        usuario=usuario,
    )
    return documento


@transaction.atomic
def nueva_version_documento(documento, archivo, usuario):
    raiz = documento.documento_padre or documento
    ultima = raiz.versiones.aggregate(maximo=Max("version"))["maximo"] or raiz.version
    ultima = max(ultima, raiz.version, documento.version)

    nueva = DocumentoProducto.objects.create(
        producto=documento.producto,
        tipo=documento.tipo,
        titulo=documento.titulo,
        descripcion=documento.descripcion,
        archivo=archivo,
        nombre_original=sanear_nombre_original(archivo.name),
        mime=getattr(archivo, "content_type", "") or "",
        tamano_bytes=archivo.size,
        hash_sha256=calcular_hash_sha256(archivo),
        version=ultima + 1,
        documento_padre=raiz,
        es_version_vigente=True,
    )
    DocumentoProducto.objects.filter(pk=raiz.pk).update(es_version_vigente=False)
    raiz.versiones.exclude(pk=nueva.pk).update(es_version_vigente=False)

    registrar_evento(
        tipo_evento=TipoEvento.NUEVA_VERSION,
        entidad="DocumentoProducto",
        entidad_id=nueva.id,
        descripcion=f"Nueva versión (v{nueva.version}) de «{nueva.titulo}».",
        antes={"version_anterior": documento.version},
        despues={"version_nueva": nueva.version},
        usuario=usuario,
    )
    return nueva


def marcar_revisado(documento, usuario, hoy=None):
    # update(): una revisión no es una edición del contenido ni debe llenar la bitácora de cambios.
    DocumentoProducto.objects.filter(pk=documento.pk).update(
        revisado_en=hoy or datetime.date.today(), revisado_por=usuario
    )
    documento.refresh_from_db()
    return documento
