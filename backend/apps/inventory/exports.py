from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

import openpyxl
from django.utils import timezone
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


HEADERS = [
    "Bodega", "SKU", "Producto", "Variante", "Unidad", "Stock inicial",
    "Stock actual", "Stock promedio", "Consumo del período", "Consumo diario",
    "Rotación", "Días de cobertura", "Valor actual",
]


def _safe_text(value):
    text = str(value or "")
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def _rows(data):
    return [[
        _safe_text(row["warehouse_name"]), _safe_text(row["product_sku"]),
        _safe_text(row["product_name"]), _safe_text(row["variant_name"] or ""),
        _safe_text(row["unit"]), Decimal(row["opening_quantity"]), Decimal(row["current_quantity"]),
        Decimal(row["average_quantity"]), Decimal(row["consumed_quantity"]),
        Decimal(row["daily_average"]),
        Decimal(row["turnover_ratio"]) if row["turnover_ratio"] is not None else "",
        Decimal(row["days_of_stock"]) if row["days_of_stock"] is not None else "",
        Decimal(row["current_value"]),
    ] for row in data["results"]]


def build_rotation_excel(*, company, data):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Rotación"
    sheet.append([_safe_text(company.name), f"Período: {data['date_from']} a {data['date_to']}"])
    sheet.append(["Generado", timezone.localtime().strftime("%Y-%m-%d %H:%M")])
    sheet.append([])
    sheet.append(HEADERS)
    for row in _rows(data):
        sheet.append(row)
    for cell in sheet[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="252525")
    sheet.freeze_panes = "A5"
    sheet.auto_filter.ref = f"A4:M{max(sheet.max_row, 4)}"
    for row in sheet.iter_rows(min_row=5, min_col=6, max_col=13):
        for cell in row[:5]:
            cell.number_format = "#,##0.000"
        row[5].number_format = "0.000"
        row[6].number_format = "0.0"
        row[7].number_format = '"$"#,##0.00'
    for column_cells in sheet.columns:
        width = min(max(max(len(str(cell.value or "")) for cell in column_cells) + 2, 12), 34)
        sheet.column_dimensions[column_cells[0].column_letter].width = width
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_rotation_pdf(*, company, data):
    output = BytesIO()
    doc = SimpleDocTemplate(
        output, pagesize=landscape(A4), leftMargin=9 * mm, rightMargin=9 * mm,
        topMargin=10 * mm, bottomMargin=10 * mm, title=f"Rotación de inventario · {company.name}",
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"Rotación de inventario · {escape(company.name)}", styles["Title"]),
        Paragraph(f"Período: {data['date_from']} a {data['date_to']} · {data['days']} días", styles["Normal"]),
        Spacer(1, 5 * mm),
    ]
    headers = ["Bodega", "SKU", "Producto", "Variante", "Unid.", "Inicial", "Actual",
               "Promedio", "Consumo", "Rotación", "Cobertura", "Valor"]
    table_rows = [headers]
    for row in data["results"]:
        table_rows.append([
            row["warehouse_name"], row["product_sku"], row["product_name"],
            row["variant_name"] or "—", row["unit"], row["opening_quantity"],
            row["current_quantity"], row["average_quantity"], row["consumed_quantity"],
            f"{row['turnover_ratio']}×" if row["turnover_ratio"] is not None else "—",
            f"{row['days_of_stock']} d" if row["days_of_stock"] is not None else "—",
            f"$ {row['current_value']}",
        ])
    table = Table(table_rows, repeatRows=1, colWidths=[value * mm for value in [24, 17, 38, 24, 14, 19, 19, 19, 20, 17, 18, 22]])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#252525")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#AAAAAA")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F2F2")]),
    ]))
    story.append(table)
    doc.build(story)
    return output.getvalue()
