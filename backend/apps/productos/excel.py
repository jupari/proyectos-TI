"""Excel de la historia de horas de un producto."""

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ENCABEZADO = PatternFill("solid", fgColor="0F766E")
BLANCA = Font(bold=True, color="FFFFFF")
HORAS = "#,##0.00"
DINERO = "#,##0"


def _titulos(hoja, fila, titulos, anchos):
    for columna, (titulo, ancho) in enumerate(zip(titulos, anchos, strict=True), start=1):
        celda = hoja.cell(row=fila, column=columna, value=titulo)
        celda.fill = ENCABEZADO
        celda.font = BLANCA
        celda.alignment = Alignment(wrap_text=True, vertical="center")
        hoja.column_dimensions[get_column_letter(columna)].width = ancho


def _tabla(hoja, titulos, anchos, filas, formatos, columnas_suma):
    """Escribe una tabla con total (fórmula SUM) en las columnas indicadas."""
    _titulos(hoja, 1, titulos, anchos)
    for fila, valores in enumerate(filas, start=2):
        for columna, valor in enumerate(valores, start=1):
            celda = hoja.cell(row=fila, column=columna, value=valor)
            if formatos.get(columna):
                celda.number_format = formatos[columna]
    ultima = len(filas) + 1
    total = ultima + 2
    hoja.cell(row=total, column=1, value="Total").font = Font(bold=True)
    for columna in columnas_suma:
        letra = get_column_letter(columna)
        celda = hoja.cell(
            row=total, column=columna, value=f"=SUM({letra}2:{letra}{max(ultima, 2)})"
        )
        celda.font = Font(bold=True)
        celda.number_format = formatos.get(columna, "General")
    hoja.freeze_panes = "A2"


def excel_de_historia(datos):
    con_costos = datos["puede_ver_costos"]
    producto = datos["producto"]
    resumen = datos["resumen"]
    libro = Workbook()

    hoja = libro.active
    hoja.title = "Resumen"
    hoja.column_dimensions["A"].width = 38
    hoja.column_dimensions["B"].width = 22
    hoja.cell(row=1, column=1, value=f"{producto['codigo']} — {producto['nombre']}").font = Font(
        bold=True, size=14
    )
    lineas = [
        ("En producción desde", producto["fecha_produccion"] or "—", None),
        ("Horas planeadas", resumen["horas_planeadas"], HORAS),
        ("Horas ejecutadas (aprobadas)", resumen["horas_ejecutadas"], HORAS),
        ("  de construcción", resumen["horas_construccion"], HORAS),
        ("  de mantenimiento y soporte", resumen["horas_posproduccion"], HORAS),
        ("Horas frente a lo planeado (%)", resumen["pct_horas"] or "—", HORAS),
        ("Primer mes con horas", resumen["primer_mes"] or "—", None),
        ("Último mes con horas", resumen["ultimo_mes"] or "—", None),
    ]
    if con_costos:
        lineas += [
            ("Costo ejecutado", resumen["costo_ejecutado"], DINERO),
            ("  de construcción", resumen["costo_construccion"], DINERO),
        ]
    for fila, (etiqueta, valor, formato) in enumerate(lineas, start=3):
        hoja.cell(row=fila, column=1, value=etiqueta)
        celda = hoja.cell(row=fila, column=2, value=valor)
        if formato and isinstance(valor, int | float):
            celda.number_format = formato

    titulos_mes = ["Mes", "Construcción (h)", "Mantenimiento y soporte (h)", "Total (h)"]
    _tabla(
        libro.create_sheet("Por mes"),
        titulos_mes,
        [12, 18, 26, 14],
        [[m["mes"], m["construccion"], m["posproduccion"], m["total"]] for m in datos["por_mes"]],
        {2: HORAS, 3: HORAS, 4: HORAS},
        [2, 3, 4],
    )

    titulos_proyecto = ["Proyecto", "Nombre", "Horas planeadas", "Horas ejecutadas", "% horas"]
    anchos_proyecto = [14, 40, 16, 16, 10]
    columnas_proyecto = [3, 4]
    if con_costos:
        titulos_proyecto.append("Costo")
        anchos_proyecto.append(16)
        columnas_proyecto.append(6)
    filas_proyecto = []
    for p in datos["por_proyecto"]:
        fila = [
            p["codigo"],
            p["nombre"],
            p["horas_planeadas"],
            p["horas_ejecutadas"],
            p["pct_horas"],
        ]
        if con_costos:
            fila.append(p["costo"])
        filas_proyecto.append(fila)
    _tabla(
        libro.create_sheet("Por proyecto"),
        titulos_proyecto,
        anchos_proyecto,
        filas_proyecto,
        {3: HORAS, 4: HORAS, 5: HORAS, 6: DINERO},
        columnas_proyecto,
    )

    titulos_persona = ["Persona", "Perfil", "Horas"]
    anchos_persona = [32, 26, 14]
    if con_costos:
        titulos_persona.append("Costo")
        anchos_persona.append(16)
    filas_persona = []
    for p in datos["por_recurso"]:
        fila = [p["nombre"], p["perfil"], p["horas"]]
        if con_costos:
            fila.append(p["costo"])
        filas_persona.append(fila)
    _tabla(
        libro.create_sheet("Por persona"),
        titulos_persona,
        anchos_persona,
        filas_persona,
        {3: HORAS, 4: DINERO},
        [3, 4] if con_costos else [3],
    )

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
