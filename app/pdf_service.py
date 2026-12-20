from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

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

ONES_MASCULINE = (
    "ноль",
    "один",
    "два",
    "три",
    "четыре",
    "пять",
    "шесть",
    "семь",
    "восемь",
    "девять",
)
ONES_FEMININE = ("ноль", "одна", "две", *ONES_MASCULINE[3:])
TEENS = (
    "десять",
    "одиннадцать",
    "двенадцать",
    "тринадцать",
    "четырнадцать",
    "пятнадцать",
    "шестнадцать",
    "семнадцать",
    "восемнадцать",
    "девятнадцать",
)
TENS = ("", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят", "девяносто")
HUNDREDS = ("", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот", "восемьсот", "девятьсот")


def _plural(number: int, one: str, few: str, many: str) -> str:
    last_two = number % 100
    if 11 <= last_two <= 14:
        return many
    last = number % 10
    if last == 1:
        return one
    if 2 <= last <= 4:
        return few
    return many


def _three_digit_words(number: int, feminine: bool = False) -> list[str]:
    words: list[str] = []
    hundreds = number // 100
    tens = number % 100
    if hundreds:
        words.append(HUNDREDS[hundreds])
    if 10 <= tens <= 19:
        words.append(TEENS[tens - 10])
    else:
        tens_digit = tens // 10
        units = tens % 10
        if tens_digit:
            words.append(TENS[tens_digit])
        if units:
            words.append((ONES_FEMININE if feminine else ONES_MASCULINE)[units])
    return words


def _integer_words(number: int) -> str:
    number = max(0, number)
    if number == 0:
        return "ноль"
    scales = (
        ("", "", "", False),
        ("тысяча", "тысячи", "тысяч", True),
        ("миллион", "миллиона", "миллионов", False),
        ("миллиард", "миллиарда", "миллиардов", False),
    )
    groups: list[int] = []
    while number:
        groups.append(number % 1000)
        number //= 1000
    result: list[str] = []
    for index in range(len(groups) - 1, -1, -1):
        group = groups[index]
        if not group:
            continue
        one, few, many, feminine = scales[index]
        result.extend(_three_digit_words(group, feminine))
        if index:
            result.append(_plural(group, one, few, many))
    return " ".join(result)


def money_in_words(amount: Decimal) -> str:
    amount = Decimal(amount).quantize(Decimal("0.01"))
    rubles = int(amount)
    kopeks = int((amount - rubles) * 100)
    ruble_label = _plural(rubles, "рубль", "рубля", "рублей")
    kopeks_label = _plural(kopeks, "копейка", "копейки", "копеек")
    return f"{_integer_words(rubles).capitalize()} {ruble_label} {kopeks:02d} {kopeks_label}"


def _register_cyrillic_font() -> tuple[str, str]:
    regular_candidates = (
        BASE_DIR / "static/fonts/DejaVuSans.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    bold_candidates = (
        BASE_DIR / "static/fonts/DejaVuSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )
    regular = next((path for path in regular_candidates if path.is_file()), None)
    bold = next((path for path in bold_candidates if path.is_file()), None)
    if regular and bold:
        if "OmkSans" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("OmkSans", str(regular)))
        if "OmkSans-Bold" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("OmkSans-Bold", str(bold)))
        return "OmkSans", "OmkSans-Bold"
    return "Helvetica", "Helvetica-Bold"


class DemoStampAndSignature(Flowable):
    def __init__(self, regular_font: str, bold_font: str):
        super().__init__()
        self.regular_font = regular_font
        self.bold_font = bold_font
        self.width = 500
        self.height = 96

    def draw(self) -> None:
        canvas = self.canv
        blue = colors.HexColor("#1c5b9e")
        canvas.saveState()
        canvas.setStrokeColor(blue)
        canvas.setFillColor(blue)
        canvas.setLineWidth(1.4)
        canvas.circle(47, 48, 34, stroke=1, fill=0)
        canvas.circle(47, 48, 29, stroke=1, fill=0)
        canvas.setFont(self.bold_font, 6.3)
        canvas.drawCentredString(47, 57, "ООО «ОМСКСПЕЦТЕХ»")
        canvas.setFont(self.regular_font, 6)
        canvas.drawCentredString(47, 45, "ОБРАЗЕЦ")
        canvas.drawCentredString(47, 35, "НЕ ДЛЯ ОПЛАТЫ")

        canvas.setFont(self.regular_font, 8)
        canvas.drawString(112, 68, "Образец подписи")
        canvas.setLineWidth(1.2)
        canvas.line(112, 47, 280, 47)
        canvas.setLineWidth(1.6)
        canvas.line(130, 49, 143, 66)
        canvas.line(143, 66, 153, 51)
        canvas.line(153, 51, 170, 62)
        canvas.line(170, 62, 183, 48)
        canvas.line(183, 48, 198, 59)
        canvas.line(198, 59, 214, 50)
        canvas.setFont(self.regular_font, 7)
        canvas.drawString(112, 34, "Уполномоченный представитель")
        canvas.setFont(self.bold_font, 7)
        canvas.drawString(330, 57, "ДЕМО-ДОКУМЕНТ")
        canvas.setFont(self.regular_font, 7)
        canvas.drawString(330, 42, "Реквизиты условные")
        canvas.restoreState()


def build_invoice_pdf(order: Order, client: User, bid: Bid | None, vehicle: Vehicle | None) -> BytesIO:
    regular_font, bold_font = _register_cyrillic_font()
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=42,
        leftMargin=42,
        topMargin=42,
        bottomMargin=38,
        title=f"Счёт №{order.id} — ОмскСпецТех",
        author=DEMO_COMPANY["name"],
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "OmkTitle",
        parent=styles["Title"],
        fontName=bold_font,
        fontSize=20,
        leading=25,
        textColor=colors.HexColor("#183b6a"),
        alignment=TA_LEFT,
        spaceAfter=7,
    )
    body = ParagraphStyle(
        "OmkBody",
        parent=styles["BodyText"],
        fontName=regular_font,
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#263745"),
    )
    small = ParagraphStyle("OmkSmall", parent=body, fontSize=7.3, leading=10)
    right = ParagraphStyle("OmkRight", parent=body, alignment=TA_RIGHT)
    center = ParagraphStyle("OmkCenter", parent=body, alignment=1)

    service_name = escape(vehicle.title if vehicle else order.category)
    price = Decimal(bid.price if bid else order.estimated_price).quantize(Decimal("0.01"))
    amount_text = f"{price:,.2f}".replace(",", " ")
    description = escape(order.description)
    date_text = order.work_date.strftime("%d.%m.%Y %H:%M")
    payer_name = order.company_name or client.company_name or client.full_name
    payer_inn = order.inn or client.inn
    payer_kpp = order.kpp or client.kpp
    payer_address = order.legal_address or client.legal_address

    content = [
        Paragraph("СЧЁТ НА ОПЛАТУ", title),
        Paragraph(
            f"№ ОСТ-{order.id:05d} от {datetime.now().strftime('%d.%m.%Y')} "
            f"<font color='#6b7883'>· демонстрационный образец</font>",
            body,
        ),
        Spacer(1, 13),
    ]
    supplier_data = [
        [
            Paragraph(
                f"<b>Поставщик:</b> {escape(DEMO_COMPANY['name'])}<br/>"
                f"Адрес: {escape(DEMO_COMPANY['address'])}<br/>"
                f"ИНН {DEMO_COMPANY['inn']} · КПП {DEMO_COMPANY['kpp']}<br/>"
                f"р/с {DEMO_COMPANY['account']} · {escape(DEMO_COMPANY['bank'])} · БИК {DEMO_COMPANY['bik']}",
                body,
            ),
            Paragraph(
                f"<b>Плательщик:</b> {escape(payer_name)}<br/>"
                f"ИНН: {escape(payer_inn or 'не указан')} · КПП: {escape(payer_kpp or 'не указан')}<br/>"
                f"Юридический адрес: {escape(payer_address or 'не указан')}<br/>"
                f"Контакт: {escape(client.phone)} · {escape(client.email)}",
                body,
            ),
        ]
    ]
    supplier = Table(supplier_data, colWidths=[255, 255])
    supplier.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f3f6f8")),
                ("BOX", (0, 0), (-1, -1), 0.55, colors.HexColor("#cbd5de")),
                ("INNERGRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#d6dee5")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    content.extend([supplier, Spacer(1, 12)])
    content.append(Paragraph(f"<b>Адрес выполнения работ:</b> {escape(order.address)}", body))
    content.append(Paragraph(f"<b>Дата и время:</b> {date_text} · <b>Плановая длительность:</b> {order.hours} ч", body))
    content.append(Spacer(1, 12))

    table_data = [
        [
            Paragraph("<b>Наименование услуги</b>", body),
            Paragraph("<b>Кол-во</b>", center),
            Paragraph("<b>Цена, ₽</b>", right),
            Paragraph("<b>НДС</b>", center),
            Paragraph("<b>Сумма, ₽</b>", right),
        ],
        [
            Paragraph(f"{service_name}<br/><font size='7.3'>{description[:350]}</font>", body),
            Paragraph("1 усл.", center),
            Paragraph(amount_text, right),
            Paragraph("Без НДС", center),
            Paragraph(amount_text, right),
        ],
    ]
    table = Table(table_data, colWidths=[210, 48, 75, 66, 88], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9eff5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#183b6a")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5de")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    content.extend(
        [
            table,
            Spacer(1, 10),
            Paragraph(f"<b>Итого к оплате: {amount_text} ₽</b>", right),
            Spacer(1, 5),
            Paragraph(f"<b>Сумма прописью:</b> {escape(money_in_words(price))}. НДС не облагается.", body),
            Spacer(1, 11),
            DemoStampAndSignature(regular_font, bold_font),
            Spacer(1, 2),
            Paragraph(
                "Учебный документ для демонстрации интерфейса. Название организации, банковские реквизиты, "
                "печать и подпись условные; счёт не является платёжным документом.",
                small,
            ),
        ]
    )
    document.build(content)
    buffer.seek(0)
    return buffer
