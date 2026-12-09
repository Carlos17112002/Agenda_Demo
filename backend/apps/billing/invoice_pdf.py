"""Generación de facturas en PDF para suscripciones SaaS."""

from io import BytesIO

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
)

from .models import Invoice


def _money(value, currency="CLP"):
    return f"{value:,.0f} {currency}"


def _styles():
    base = getSampleStyleSheet()
    return {
        "brand": ParagraphStyle(
            "brand", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=20, textColor=colors.HexColor("#E50914"),
            spaceAfter=2,
        ),
        "subtitle": ParagraphStyle(
            "subtitle", parent=base["Normal"], fontName="Helvetica",
            fontSize=10, textColor=colors.HexColor("#5F636B"),
            spaceAfter=10,
        ),
        "heading": ParagraphStyle(
            "heading", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=12, textColor=colors.HexColor("#121317"),
            spaceBefore=12, spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "body", parent=base["Normal"], fontName="Helvetica",
            fontSize=9.5, textColor=colors.HexColor("#121317"),
            leading=13, spaceAfter=4,
        ),
        "small": ParagraphStyle(
            "small", parent=base["Normal"], fontName="Helvetica",
            fontSize=8, textColor=colors.HexColor("#5F636B"),
            leading=10,
        ),
        "right": ParagraphStyle(
            "right", parent=base["Normal"], fontName="Helvetica",
            fontSize=9.5, textColor=colors.HexColor("#121317"),
            alignment=2,
        ),
    }


def generate_invoice_pdf(invoice: Invoice) -> bytes:
    """Genera el PDF de una factura y devuelve los bytes del archivo."""
    company = invoice.company
    subscription = invoice.subscription
    plan = subscription.plan

    styles = _styles()
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Factura {invoice.number}",
        author=company.name,
    )

    elements = []

    # Encabezado con marca de la empresa
    elements.append(Paragraph("AGENDA", styles["brand"]))
    elements.append(Paragraph(
        "Factura electrónica — suscripción SaaS", styles["subtitle"]
    ))
    elements.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E4E4E9")))
    elements.append(Spacer(1, 8))

    # Datos de la factura (izquierda empresa, derecha factura)
    invoice_data = [
        [Paragraph("Factura Nº", styles["body"]), Paragraph(invoice.number, styles["right"])],
        [Paragraph("Fecha de emisión", styles["body"]), Paragraph(
            timezone.localtime(invoice.issued_at).strftime("%d/%m/%Y"), styles["right"]
        )],
        [Paragraph("Vencimiento", styles["body"]), Paragraph(
            timezone.localtime(invoice.due_at).strftime("%d/%m/%Y")
            if invoice.due_at else "—", styles["right"]
        )],
        [Paragraph("Estado", styles["body"]), Paragraph(
            dict(Invoice.Status.choices).get(invoice.status, invoice.status), styles["right"]
        )],
    ]
    invoice_table = Table(invoice_data, colWidths=[70 * mm, 90 * mm])
    invoice_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    elements.append(invoice_table)
    elements.append(Spacer(1, 10))

    # Emisor y cliente
    elements.append(Paragraph("Emisor", styles["heading"]))
    elements.append(Paragraph(
        f"<b>{company.name}</b><br/>"
        f"{getattr(company, 'tax_identifier', '') or 'Sin RUT'}", styles["body"]
    ))
    elements.append(Spacer(1, 6))
    elements.append(Paragraph("Cliente", styles["heading"]))
    elements.append(Paragraph(
        f"<b>{company.name}</b><br/>"
        f"Plan: {plan.name}", styles["body"]
    ))
    elements.append(Spacer(1, 10))

    # Tabla de conceptos
    elements.append(Paragraph("Conceptos", styles["heading"]))
    invoice_items = list(invoice.items.all())
    if invoice_items:
        concept_data = [
            [Paragraph("Descripción", styles["body"]),
             Paragraph("Cantidad", styles["right"]),
             Paragraph("Valor unitario", styles["right"]),
             Paragraph("Total", styles["right"])],
            *[
                [
                    Paragraph(item.description, styles["small"]),
                    Paragraph(str(item.quantity), styles["right"]),
                    Paragraph(_money(item.unit_amount, invoice.currency), styles["right"]),
                    Paragraph(_money(item.total, invoice.currency), styles["right"]),
                ]
                for item in invoice_items
            ],
        ]
    else:
        concept_data = [
            [Paragraph("Descripción", styles["body"]),
             Paragraph("Período", styles["body"]),
             Paragraph("Subtotal", styles["right"]),
             Paragraph("Impuesto", styles["right"]),
             Paragraph("Total", styles["right"])],
            [Paragraph(
                f"Suscripción {plan.name} ({plan.billing_period})", styles["small"]
            ),
             Paragraph(
                 f"{timezone.localtime(invoice.period_start).strftime('%d/%m/%Y')} — "
                 f"{timezone.localtime(invoice.period_end).strftime('%d/%m/%Y')}"
                 if invoice.period_start and invoice.period_end else "—", styles["small"]
             ),
             Paragraph(_money(invoice.subtotal, invoice.currency), styles["right"]),
             Paragraph(_money(invoice.tax, invoice.currency), styles["right"]),
             Paragraph(_money(invoice.total, invoice.currency), styles["right"])],
        ]
    concept_table = Table(
        concept_data,
        colWidths=([85 * mm, 20 * mm, 37 * mm, 37 * mm] if invoice_items
                   else [50 * mm, 30 * mm, 30 * mm, 25 * mm, 25 * mm]),
        repeatRows=1,
    )
    concept_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F6F6F8")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E4E4E9")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(concept_table)
    elements.append(Spacer(1, 10))

    # Totales
    totals_data = [
        [Paragraph("Subtotal", styles["body"]), Paragraph(_money(invoice.subtotal, invoice.currency), styles["right"])],
        [Paragraph("Impuesto", styles["body"]), Paragraph(_money(invoice.tax, invoice.currency), styles["right"])],
        [Paragraph("<b>Total</b>", styles["body"]), Paragraph(f"<b>{_money(invoice.total, invoice.currency)}</b>", styles["right"])],
    ]
    totals_table = Table(totals_data, colWidths=[140 * mm, 40 * mm])
    totals_table.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, 2), (-1, 2), 0.75, colors.HexColor("#E4E4E9")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    elements.append(totals_table)
    elements.append(Spacer(1, 14))

    # Pie
    elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#E4E4E9")))
    elements.append(Spacer(1, 6))
    elements.append(Paragraph(
        f"Generado el {timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')} "
        f"— {settings.PUBLIC_BASE_URL}", styles["small"]
    ))
    elements.append(Paragraph(
        "AGENDA — plataforma de agendamiento y gestión comercial. "
        "Este documento es un comprobante de cobro de suscripción SaaS.", styles["small"]
    ))

    doc.build(elements)
    pdf = buffer.getvalue()
    buffer.close()
    return pdf