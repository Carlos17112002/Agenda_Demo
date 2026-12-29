from html import escape
from io import BytesIO
from zoneinfo import ZoneInfo

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import Booking


def generate_booking_receipt_pdf(booking: Booking) -> bytes:
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReceiptTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=20, textColor=colors.HexColor("#171717"), spaceAfter=8,
    )
    body_style = ParagraphStyle(
        "ReceiptBody", parent=styles["Normal"], fontName="Helvetica",
        fontSize=10, leading=15, textColor=colors.HexColor("#252525"),
    )
    label_style = ParagraphStyle(
        "ReceiptLabel", parent=body_style, textColor=colors.HexColor("#646464"),
    )
    local_start = timezone.localtime(
        booking.start_at, ZoneInfo(booking.branch.timezone),
    )
    status = dict(booking.Status.choices).get(booking.status, booking.status)
    amount = f"${booking.price:,.0f}".replace(",", ".")
    if booking.customer_package_id is not None:
        amount = f"Incluido en {booking.customer_package.name}"
    company_name = escape(booking.company.display_name or booking.company.name)
    rows = [
        [Paragraph("Código de reserva", label_style), Paragraph(escape(booking.public_code), body_style)],
        [Paragraph("Estado", label_style), Paragraph(escape(status), body_style)],
        [Paragraph("Cliente", label_style), Paragraph(escape(booking.customer.first_name), body_style)],
        [Paragraph("Servicio", label_style), Paragraph(escape(booking.service_name), body_style)],
        [Paragraph("Profesional", label_style), Paragraph(escape(str(booking.worker)), body_style)],
        [Paragraph("Sucursal", label_style), Paragraph(escape(booking.branch.name), body_style)],
        [Paragraph("Fecha y hora", label_style), Paragraph(
            escape(local_start.strftime("%d/%m/%Y · %H:%M")), body_style,
        )],
        [Paragraph("Duración", label_style), Paragraph(
            f"{booking.duration_minutes} min", body_style,
        )],
        [Paragraph("Valor", label_style), Paragraph(escape(amount), body_style)],
    ]
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=22 * mm, bottomMargin=20 * mm,
        title=f"Comprobante de reserva {booking.public_code}",
        author=company_name,
    )
    table = Table(rows, colWidths=[48 * mm, 112 * mm], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor("#E4E4E9")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    document.build([
        Paragraph(company_name, title_style),
        Paragraph("Comprobante de reserva", styles["Heading2"]),
        Spacer(1, 10 * mm),
        table,
        Spacer(1, 12 * mm),
        Paragraph(
            "Presenta este comprobante en la sucursal. Conserva el código para consultar o "
            "gestionar tu reserva en línea.",
            body_style,
        ),
    ])
    return buffer.getvalue()
