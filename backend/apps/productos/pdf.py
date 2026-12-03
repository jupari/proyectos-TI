"""Hoja de vida del producto en PDF (docs/plan/fase-16-hoja-de-vida-producto.md, fase 7).

Reúne lo que ya vive en la ficha: datos, proyectos, historia de horas, clientes, repositorios,
versiones, instalaciones, contactos, documentación y accesos. **Nunca lleva claves**: los accesos
solo dicen dónde vive cada una, y esa sección se incluye únicamente para quien puede verla en la
aplicación."""

import datetime
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .documentacion import lista_de_verificacion
from .historia import historia_horas
from .models import Acceso

ESTILOS = getSampleStyleSheet()
CELDA = ParagraphStyle(
    "celda", parent=ESTILOS["BodyText"], fontSize=8, leading=10, alignment=TA_LEFT
)
CELDA_NEGRITA = ParagraphStyle("celda_negrita", parent=CELDA, fontName="Helvetica-Bold")
ENCABEZADO = ParagraphStyle(
    "encabezado", parent=CELDA, fontName="Helvetica-Bold", textColor=colors.white
)
NOTA = ParagraphStyle("nota", parent=CELDA, textColor=colors.HexColor("#6b7280"))
# El título de una sección no se queda solo al final de la página: va con su tabla.
TITULO_SECCION = ParagraphStyle("titulo_seccion", parent=ESTILOS["Heading2"], keepWithNext=1)

ANCHO_UTIL = letter[0] - 3.6 * cm
NIVELES = {"obligatorio": "Obligatorio", "recomendado": "Recomendado", "opcional": "Opcional"}


def _p(texto, estilo=CELDA):
    """Párrafo con el texto escapado: lo que escriben los usuarios no se interpreta como marcado."""
    return Paragraph(escape(str(texto)) if texto not in (None, "") else "—", estilo)


def _fecha(valor):
    return valor.isoformat() if valor else "—"


def _numero(valor):
    return f"{valor:,.1f}".replace(",", " ") if valor is not None else "—"


def _dinero(valor):
    return f"$ {valor:,.0f}".replace(",", ".") if valor is not None else "—"


def _tabla(encabezados, filas, anchos):
    datos = [[_p(h, ENCABEZADO) for h in encabezados]] + [[_p(c) for c in fila] for fila in filas]
    tabla = Table(datos, colWidths=[a * ANCHO_UTIL for a in anchos], repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f3f4f6")],
                ),
            ]
        )
    )
    return tabla


def _ficha(pares):
    """Tabla de dos columnas de «campo / valor» (cuatro celdas por fila)."""
    filas = []
    for i in range(0, len(pares), 2):
        fila = []
        for etiqueta, valor in pares[i : i + 2]:
            fila += [_p(etiqueta, CELDA_NEGRITA), _p(valor)]
        while len(fila) < 4:
            fila.append(_p(""))
        filas.append(fila)
    tabla = Table(filas, colWidths=[a * ANCHO_UTIL for a in (0.16, 0.34, 0.16, 0.34)])
    tabla.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0fdfa")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f0fdfa")),
            ]
        )
    )
    return tabla


def _seccion(cuerpo, titulo):
    cuerpo.append(Spacer(1, 0.4 * cm))
    cuerpo.append(Paragraph(escape(titulo), TITULO_SECCION))


def _texto_largo(cuerpo, etiqueta, valor):
    if valor:
        cuerpo.append(Paragraph(f"<b>{escape(etiqueta)}</b>", CELDA))
        cuerpo.append(Paragraph(escape(valor).replace("\n", "<br/>"), ESTILOS["BodyText"]))


def _filas_accesos(producto):
    accesos = (
        Acceso.objects.filter(instalacion__producto=producto, activo=True)
        .select_related("instalacion", "instalacion__cliente", "responsable")
        .order_by("instalacion__ambiente", "tipo", "usuario")
    )
    filas = []
    for a in accesos:
        cliente = f" · {a.instalacion.cliente.nombre}" if a.instalacion.cliente_id else ""
        filas.append(
            [
                f"{a.instalacion.get_ambiente_display()}{cliente}",
                a.get_tipo_display(),
                a.usuario,
                a.donde_vive_la_clave,
                a.responsable.nombre_completo if a.responsable else "—",
                _fecha(a.ultima_rotacion),
                _fecha(a.vence_en),
            ]
        )
    return filas


def generar_pdf_hoja_de_vida(
    producto, con_costos=False, con_accesos=False, hoy=None, comprimir=True
):
    """Bytes del PDF de la hoja de vida. `con_costos` incluye dinero (solo `ADMIN` y `PMO`);
    `con_accesos` incluye dónde vive cada clave (solo quien puede verlo en la aplicación)."""
    hoy = hoy or datetime.date.today()
    buffer = io.BytesIO()
    documento = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        title=f"Hoja de vida {producto.codigo}",
        pageCompression=1 if comprimir else 0,
    )

    cuerpo = [
        Paragraph(f"Hoja de vida — {escape(producto.codigo)}", ESTILOS["Title"]),
        Paragraph(escape(producto.nombre), ESTILOS["Heading2"]),
        Spacer(1, 0.2 * cm),
        _ficha(
            [
                ("Ciclo de vida", producto.get_ciclo_vida_display()),
                ("Criticidad", producto.get_criticidad_display()),
                ("Tipo", producto.get_tipo_display()),
                ("Versión actual", producto.version_actual),
                ("En producción desde", _fecha(producto.fecha_produccion)),
                ("Área", producto.area.nombre if producto.area else None),
                (
                    "Propietario",
                    producto.propietario.nombre_completo if producto.propietario else None,
                ),
                (
                    "Líder técnico",
                    producto.lider_tecnico.nombre_completo if producto.lider_tecnico else None,
                ),
            ]
        ),
        Spacer(1, 0.3 * cm),
    ]
    _texto_largo(cuerpo, "Propósito", producto.proposito)
    _texto_largo(cuerpo, "Descripción", producto.descripcion)
    _texto_largo(cuerpo, "Tecnologías", producto.stack)
    _texto_largo(cuerpo, "Nivel de servicio", producto.sla)

    # --- Proyectos y horas ---------------------------------------------------------------
    historia = historia_horas(producto, con_costos=con_costos)
    resumen = historia["resumen"]
    _seccion(cuerpo, "Historia de horas")
    pares = [
        ("Horas planeadas", _numero(resumen["horas_planeadas"])),
        ("Horas ejecutadas", _numero(resumen["horas_ejecutadas"])),
        ("Construcción", _numero(resumen["horas_construccion"])),
        ("Mantenimiento y soporte", _numero(resumen["horas_posproduccion"])),
        ("Primer mes con horas", resumen["primer_mes"]),
        ("Último mes con horas", resumen["ultimo_mes"]),
    ]
    if con_costos:
        pares += [
            ("Costo ejecutado", _dinero(resumen["costo_ejecutado"])),
            ("Costo de construcción", _dinero(resumen["costo_construccion"])),
        ]
    cuerpo.append(_ficha(pares))
    if historia["por_proyecto"]:
        cuerpo.append(Spacer(1, 0.2 * cm))
        encabezados = ["Proyecto", "Planeadas", "Ejecutadas", "% de lo planeado"]
        anchos = [0.5, 0.15, 0.15, 0.2]
        if con_costos:
            encabezados.append("Costo")
            anchos = [0.4, 0.14, 0.14, 0.16, 0.16]
        filas = []
        for p in historia["por_proyecto"]:
            fila = [
                f"{p['codigo']} — {p['nombre']}",
                _numero(p["horas_planeadas"]),
                _numero(p["horas_ejecutadas"]),
                _numero(p["pct_horas"]),
            ]
            if con_costos:
                fila.append(_dinero(p["costo"]))
            filas.append(fila)
        cuerpo.append(_tabla(encabezados, filas, anchos))

    # --- Clientes -----------------------------------------------------------------------------
    _seccion(cuerpo, "Clientes")
    clientes = producto.clientes.filter(activo=True).select_related("cliente")
    if clientes:
        cuerpo.append(
            _tabla(
                ["Cliente", "Alias de la aplicación", "Estado", "Desde", "Versión", "Contrato"],
                [
                    [
                        c.cliente.nombre,
                        c.alias,
                        c.get_estado_display(),
                        _fecha(c.desde),
                        c.version_entregada,
                        c.referencia_contrato,
                    ]
                    for c in clientes
                ],
                [0.22, 0.2, 0.11, 0.12, 0.1, 0.25],
            )
        )
    else:
        cuerpo.append(Paragraph("Sin clientes registrados.", NOTA))

    # --- Código, versiones e instalaciones ------------------------------------------------------
    _seccion(cuerpo, "Repositorios de código")
    repos = producto.repositorios.filter(activo=True)
    if repos:
        cuerpo.append(
            _tabla(
                ["Repositorio", "Contiene", "Proveedor", "Rama", "Dirección"],
                [
                    [
                        r.nombre,
                        r.get_rol_display(),
                        r.get_proveedor_display(),
                        r.rama_produccion,
                        r.url,
                    ]
                    for r in repos
                ],
                [0.17, 0.15, 0.13, 0.1, 0.45],
            )
        )
    else:
        cuerpo.append(Paragraph("Sin repositorios registrados.", NOTA))

    _seccion(cuerpo, "Versiones publicadas")
    versiones = producto.versiones.filter(activo=True).select_related("proyecto")
    if versiones:
        cuerpo.append(
            _tabla(
                ["Versión", "Fecha", "Proyecto", "Qué cambió"],
                [
                    [v.version, _fecha(v.fecha), v.proyecto.codigo if v.proyecto else None, v.notas]
                    for v in versiones
                ],
                [0.12, 0.14, 0.16, 0.58],
            )
        )
    else:
        cuerpo.append(Paragraph("Sin versiones registradas.", NOTA))

    _seccion(cuerpo, "Dónde está instalado")
    instalaciones = producto.instalaciones.filter(activo=True).select_related(
        "cliente", "responsable"
    )
    if instalaciones:
        cuerpo.append(
            _tabla(
                [
                    "Ambiente",
                    "Alojamiento",
                    "Dirección",
                    "Versión",
                    "Último despliegue",
                    "Responsable",
                ],
                [
                    [
                        i.get_ambiente_display(),
                        i.get_alojamiento_display()
                        + (f" · {i.cliente.nombre}" if i.cliente_id else ""),
                        i.url or i.host,
                        i.version_desplegada,
                        _fecha(i.fecha_ultimo_despliegue),
                        i.responsable.nombre_completo if i.responsable else None,
                    ]
                    for i in instalaciones
                ],
                [0.12, 0.22, 0.27, 0.1, 0.14, 0.15],
            )
        )
    else:
        cuerpo.append(Paragraph("Sin instalaciones registradas.", NOTA))

    _seccion(cuerpo, "Soporte y escalamiento")
    contactos = producto.contactos.filter(activo=True)
    if contactos:
        cuerpo.append(
            _tabla(
                ["Orden", "Rol", "Nombre", "Correo", "Teléfono", "Canal"],
                [[c.orden, c.rol, c.nombre, c.correo, c.telefono, c.canal] for c in contactos],
                [0.08, 0.2, 0.2, 0.22, 0.12, 0.18],
            )
        )
    else:
        cuerpo.append(Paragraph("Sin contactos registrados.", NOTA))

    # --- Documentación ---------------------------------------------------------------------------
    verificacion = lista_de_verificacion(producto, hoy=hoy)
    completitud = verificacion["completitud"]
    _seccion(cuerpo, "Documentación")
    cuerpo.append(
        Paragraph(
            f"Documentos obligatorios: {completitud['obligatorios_cumplidos']} de "
            f"{completitud['obligatorios_total']} ({completitud['porcentaje']} %).",
            ESTILOS["BodyText"],
        )
    )
    if completitud["faltantes"]:
        cuerpo.append(Paragraph(f"Faltan: {escape(', '.join(completitud['faltantes']))}.", NOTA))
    filas = []
    for tipo in verificacion["tipos"]:
        if not tipo["documentos"]:
            filas.append([tipo["etiqueta"], NIVELES[tipo["nivel"]], "Pendiente", None, None])
        for doc in tipo["documentos"]:
            donde = doc["enlace"] if doc["enlace"] else f"Archivo: {doc['nombre_original']}"
            revision = doc["revisado_en"] or "Sin revisión"
            if doc["desactualizado"]:
                revision += " (más de un año)"
            filas.append(
                [
                    tipo["etiqueta"],
                    NIVELES[tipo["nivel"]],
                    f"{doc['titulo']} (v{doc['version']})",
                    donde,
                    revision,
                ]
            )
    cuerpo.append(Spacer(1, 0.2 * cm))
    cuerpo.append(
        _tabla(
            ["Tipo", "Nivel", "Documento", "Dónde está", "Revisión"],
            filas,
            [0.2, 0.14, 0.22, 0.29, 0.15],
        )
    )

    # --- Accesos: solo dónde vive cada clave, y solo para quien puede verlos ---------------
    if con_accesos:
        _seccion(cuerpo, "Accesos (dónde vive cada clave)")
        cuerpo.append(Paragraph("Este documento no contiene claves, solo su ubicación.", NOTA))
        filas_accesos = _filas_accesos(producto)
        if filas_accesos:
            cuerpo.append(Spacer(1, 0.2 * cm))
            cuerpo.append(
                _tabla(
                    [
                        "Instalación",
                        "Tipo",
                        "Usuario",
                        "Dónde vive la clave",
                        "Responsable",
                        "Rotada",
                        "Vence",
                    ],
                    filas_accesos,
                    [0.14, 0.12, 0.12, 0.26, 0.14, 0.11, 0.11],
                )
            )
        else:
            cuerpo.append(Paragraph("Sin accesos registrados.", NOTA))

    def pie(lienzo, doc):
        lienzo.saveState()
        lienzo.setFont("Helvetica", 7)
        lienzo.setFillColor(colors.HexColor("#6b7280"))
        lienzo.drawString(
            1.8 * cm,
            1.0 * cm,
            f"{producto.codigo} · Hoja de vida generada el {hoy.isoformat()} · No contiene claves",
        )
        lienzo.drawRightString(letter[0] - 1.8 * cm, 1.0 * cm, f"Página {doc.page}")
        lienzo.restoreState()

    documento.build(cuerpo, onFirstPage=pie, onLaterPages=pie)
    return buffer.getvalue()
