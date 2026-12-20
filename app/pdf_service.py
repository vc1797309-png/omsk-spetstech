from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import Bid, Order, User, Vehicle


BASE_DIR = Path(__file__).resolve().parents[1]
DEMO_COMPANY = {
    "name": "ООО «ОмскСпецТех»",
    "address": "644050, г. Омск, ул. Нефтезаводская, 30",
    "inn": "5500000000",
    "kpp": "550001001",
    "account": "00000000000000000000",
    "bank": "Демо-банк, Омск",
    "bik": "000000000",
}


def _register_cyrillic_font() -> tuple[str, str]:
    regular_candidates = (
        BASE_DIR / "static/fonts/DejaVuSans.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    bold_candidates = (
        BASE_DIR / "static/fonts/DejaVuSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )
    regular = next((p for p in regular_candidates if p.is_file()), None)
    bold = next((p for p in bold_candidates if p.is_file()), None)
    if regular and bold:
        if "OmkSans" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("OmkSans", str(regular)))
        if "OmkSans-Bold" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("OmkSans-Bold", str(bold)))
        return "OmkSans", "OmkSans-Bold"
    return "Helvetica", "Helvetica-Bold"


def build_invoice_pdf(order: Order, client: User, bid: Bid | None, vehicle: Vehicle | None) -> bytes:
    regular_font, bold_font = _register_cyrillic_font()
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=42,
        leftMargin=42,
        topMargin=44,
        bottomMargin=42,
        title=f"Счёт №{order.id} — ОмскСпецТех",
        author=DEMO_COMPANY["name"],
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "OmkTitle",
        parent=styles["Title"],
        fontName=bold_font,
        fontSize=21,
        leading=26,
        textColor=colors.HexColor("#18312e"),
        alignment=TA_LEFT,
        spaceAfter=8,
    )
    body = ParagraphStyle(
        "OmkBody",
        parent=styles["BodyText"],
        fontName=regular_font,
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#33403f"),
    )
    small = ParagraphStyle("OmkSmall", parent=body, fontSize=8, leading=11)
    right = ParagraphStyle("OmkRight", parent=body, alignment=TA_RIGHT)

    service_name = escape(vehicle.title if vehicle else order.category)
    price = bid.price if bid else order.estimated_price
    description = escape(order.description)
    date_text = order.work_date.strftime("%d.%m.%Y %H:%M")
    amount_text = f"{price:,.2f}".replace(",", " ")
    client_name = escape(client.full_name)
    client_phone = escape(client.phone)
    client_email = escape(client.email)
    address = escape(order.address)
    content = [
        Paragraph("СЧЁТ НА ОПЛАТУ", title),
        Paragraph(f"№ ОСТ-{order.id:05d} от {datetime.now().strftime('%d.%m.%Y')}", body),
        Spacer(1, 12),
        Paragraph(f"<b>Поставщик:</b> {DEMO_COMPANY['name']}", body),
        Paragraph(f"Адрес: {DEMO_COMPANY['address']}", body),
        Paragraph(
            f"ИНН {DEMO_COMPANY['inn']} · КПП {DEMO_COMPANY['kpp']} · "
            f"р/с {DEMO_COMPANY['account']} · {DEMO_COMPANY['bank']} · БИК {DEMO_COMPANY['bik']}",
            small,
        ),
        Spacer(1, 12),
        Paragraph(f"<b>Заказчик:</b> {client_name}", body),
        Paragraph(f"Телефон: {client_phone} · Email: {client_email}", body),
        Paragraph(f"Адрес работ: {address}", body),
        Paragraph(f"Дата и время: {date_text}", body),
        Spacer(1, 14),
    ]
    table_data = [
        [
            Paragraph("<b>Услуга</b>", body),
            Paragraph("<b>Кол-во</b>", right),
            Paragraph("<b>Цена, ₽</b>", right),
            Paragraph("<b>Сумма, ₽</b>", right),
        ],
        [
            Paragraph(
                f"{service_name}<br/><font size='8'>{description[:350]}</font>",
                body,
            ),
            Paragraph("1 усл.", right),
            Paragraph(amount_text, right),
            Paragraph(amount_text, right),
        ],
    ]
    table = Table(table_data, colWidths=[270, 55, 75, 75], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef3ef")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#18312e")),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#d7dfda")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    content.extend(
        [
            table,
            Spacer(1, 12),
            Paragraph(f"<b>Итого: {amount_text} ₽</b>", right),
            Spacer(1, 20),
            Paragraph(
                "Демонстрационный документ. Реквизиты приведены для макета и не являются "
                "платёжными реквизитами реальной организации.",
                small,
            ),
        ]
    )
    document.build(content)
    return buffer.getvalue()
