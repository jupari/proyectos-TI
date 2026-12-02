"""`catalog-info.yaml` del producto, en el formato del catálogo de software de Backstage
(docs/plan/fase-16-hoja-de-vida-producto.md, fase 7).

Sirve para que quien ya use Backstage (u otro catálogo que lea ese formato) importe el producto sin
rehacer la ficha. Solo lleva datos públicos de la hoja de vida: **nunca accesos ni claves**."""

import json
import re
import unicodedata

from apps.core.choices import CicloVidaProducto, TipoProducto

CICLO_BACKSTAGE = {
    CicloVidaProducto.EN_DESARROLLO: "experimental",
    CicloVidaProducto.PRODUCCION: "production",
    CicloVidaProducto.SOPORTE: "production",
    CicloVidaProducto.DEPRECADO: "deprecated",
    CicloVidaProducto.RETIRADO: "deprecated",
}
TIPO_BACKSTAGE = {
    TipoProducto.APLICACION_WEB: "website",
    TipoProducto.API: "service",
    TipoProducto.MOVIL: "website",
    TipoProducto.INTEGRACION: "service",
    TipoProducto.DATOS: "service",
    TipoProducto.INFRAESTRUCTURA: "service",
    TipoProducto.OTRO: "service",
}


def _slug(texto):
    """Nombre válido para Backstage: minúsculas, dígitos y guiones, de hasta 63 caracteres."""
    sin_tildes = unicodedata.normalize("NFKD", texto or "")
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")[:63].strip("-")


def _cadena(valor):
    # Una cadena JSON es un escalar YAML válido y evita tener que escapar a mano.
    return json.dumps(valor, ensure_ascii=False)


def generar_catalog_info(producto):
    nombre = _slug(f"{producto.codigo}-{producto.nombre}") or _slug(producto.codigo)
    area = _slug(producto.area.nombre) if producto.area else ""
    propietario = f"group:default/{area}" if area else "unknown"

    enlaces = []
    for r in producto.repositorios.filter(activo=True):
        enlaces.append((r.url, f"Repositorio: {r.nombre}"))
        if r.url_ci:
            enlaces.append((r.url_ci, f"CI/CD: {r.nombre}"))
    for i in producto.instalaciones.filter(activo=True, ambiente="PRODUCCION").exclude(url=""):
        enlaces.append((i.url, "Producción" + (f" · {i.cliente.nombre}" if i.cliente_id else "")))
    for d in producto.documentos.filter(activo=True, es_version_vigente=True).exclude(enlace=""):
        enlaces.append((d.enlace, d.titulo))

    lineas = [
        "apiVersion: backstage.io/v1alpha1",
        "kind: Component",
        "metadata:",
        f"  name: {nombre}",
        f"  title: {_cadena(producto.nombre)}",
        f"  description: {_cadena(producto.proposito or producto.descripcion or producto.nombre)}",
        "  annotations:",
        f"    seguimiento-ti/codigo: {_cadena(producto.codigo)}",
    ]
    if producto.version_actual:
        lineas.append(f"    seguimiento-ti/version: {_cadena(producto.version_actual)}")
    if enlaces:
        lineas.append("  links:")
        for url, titulo in enlaces:
            lineas += [f"    - url: {_cadena(url)}", f"      title: {_cadena(titulo)}"]
    lineas += [
        "spec:",
        f"  type: {TIPO_BACKSTAGE.get(producto.tipo, 'service')}",
        f"  lifecycle: {CICLO_BACKSTAGE.get(producto.ciclo_vida, 'experimental')}",
        f"  owner: {_cadena(propietario)}",
    ]
    return "\n".join(lineas) + "\n"
