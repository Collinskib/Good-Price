import io
import os
import urllib.request

from django.conf import settings
from django.utils import timezone
from PIL import Image as PILImage

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

# Good Price brand palette (tailwind.config.js)
PRIMARY = colors.HexColor('#10B981')
SECONDARY = colors.HexColor('#064E3B')
ACCENT = colors.HexColor('#4ADE80')
TEXT = colors.HexColor('#111827')
MUTED = colors.HexColor('#6B7280')
BORDER = colors.HexColor('#E5E7EB')
ROW_TINT = colors.HexColor('#ECFDF5')
HEADER_TEXT_MUTED = colors.HexColor('#A7F3D0')

PAGE_WIDTH = A4[0]
CONTENT_WIDTH = PAGE_WIDTH - 36 * mm

_brand = ParagraphStyle(
    'brand', fontName='Helvetica-Bold', fontSize=15, leading=19,
    textColor=colors.white,
)
_tagline = ParagraphStyle(
    'tagline', fontName='Helvetica', fontSize=8.5, leading=11,
    textColor=HEADER_TEXT_MUTED,
)
_title = ParagraphStyle(
    'title', fontName='Helvetica-Bold', fontSize=18, leading=22,
    textColor=SECONDARY,
)
_muted = ParagraphStyle(
    'muted', fontName='Helvetica', fontSize=9, leading=12, textColor=MUTED,
)
_cell = ParagraphStyle(
    'cell', fontName='Helvetica', fontSize=10, leading=13, textColor=TEXT,
)
_cell_store = ParagraphStyle(
    'cell_store', fontName='Helvetica', fontSize=8, leading=10,
    textColor=MUTED,
)
_head = ParagraphStyle(
    'head', fontName='Helvetica-Bold', fontSize=9.5, leading=12,
    textColor=colors.white,
)
_head_right = ParagraphStyle(
    'head_right', parent=_head, alignment=TA_RIGHT,
)
_qty = ParagraphStyle('qty', parent=_cell, alignment=TA_CENTER)
_money = ParagraphStyle('money', parent=_cell, alignment=TA_RIGHT)
_total_label = ParagraphStyle(
    'total_label', fontName='Helvetica-Bold', fontSize=11, leading=14,
    textColor=SECONDARY, alignment=TA_RIGHT,
)
_total_value = ParagraphStyle(
    'total_value', fontName='Helvetica-Bold', fontSize=12, leading=14,
    textColor=SECONDARY, alignment=TA_RIGHT,
)
_note = ParagraphStyle(
    'note', fontName='Helvetica-Oblique', fontSize=8.5, leading=11,
    textColor=MUTED,
)


def _image_source(product):
    """
    Return a path or BytesIO for the product's primary image, or None.
    Handles both remote URLs and local media files.
    """
    url = product.get_primary_image_url()
    if not url:
        return None
    try:
        if url.startswith(('http://', 'https://')):
            req = urllib.request.Request(
                url, headers={'User-Agent': 'Mozilla/5.0'}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return io.BytesIO(resp.read())
        rel = url
        if rel.startswith(settings.MEDIA_URL):
            rel = rel[len(settings.MEDIA_URL):]
        path = os.path.join(settings.MEDIA_ROOT, rel.lstrip('/'))
        if os.path.exists(path):
            return path
    except Exception:
        return None
    return None


def _scaled_image(source, max_w=16 * mm, max_h=16 * mm):
    """
    Build a reportlab Image scaled to fit inside the given box. The image is
    flattened onto white, downscaled and re-encoded as JPEG so large source
    files don't bloat the PDF.
    """
    if source is None:
        return None
    try:
        with PILImage.open(source) as pil:
            width, height = pil.size
            if not width or not height:
                return None
            rgba = pil.convert('RGBA')
            flat = PILImage.new('RGB', rgba.size, (255, 255, 255))
            flat.paste(rgba, mask=rgba.split()[-1])
            flat.thumbnail((360, 360), PILImage.LANCZOS)
            buf = io.BytesIO()
            flat.save(buf, format='JPEG', quality=72, optimize=True)
            buf.seek(0)
        scale = min(max_w / width, max_h / height)
        return Image(buf, width=width * scale, height=height * scale)
    except Exception:
        return None


def build_order_pdf(lines, total, surcharge_applied=False, order=None):
    """
    Render a branded order-summary PDF and return the PDF bytes. Nothing is
    stored.

    - Quote mode (order=None): lines come from whatsapp_tags.quote_rows and
      `total` is the quoted total (same calculation as the WhatsApp message).
    - Order mode (order=Order): lines come from the order's stored items and
      `total` is order.total, so the PDF always matches the placed order.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title='Good Price — Order Summary',
        author='Good Price Wholesale Suppliers',
    )

    story = []

    # Brand header band
    logo_path = os.path.join(settings.BASE_DIR, 'static', 'images', 'logo.jpeg')
    logo = _scaled_image(logo_path, 14 * mm, 14 * mm)
    brand_block = [
        Paragraph(
            'GOOD PRICE <font color="#4ADE80">WHOLESALE SUPPLIERS</font>',
            _brand,
        ),
        Paragraph('Order Summary', _tagline),
    ]
    header = Table(
        [[logo or '', brand_block]],
        colWidths=[20 * mm, CONTENT_WIDTH - 20 * mm],
        style=TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), SECONDARY),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 12),
            ('RIGHTPADDING', (0, 0), (-1, -1), 12),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ]),
    )
    story.append(header)
    story.append(Spacer(1, 8 * mm))

    story.append(Paragraph('Order Summary', _title))
    if order is not None:
        story.append(Paragraph(
            'Order %s &bull; %s'
            % (order.order_number, order.created_at.strftime('%d %b %Y, %H:%M')),
            _muted,
        ))
        customer_bits = _order_customer_lines(order)
        for bit in customer_bits:
            story.append(Paragraph(bit, _muted))
    else:
        story.append(Paragraph(
            'Generated %s via WhatsApp order request'
            % timezone.now().strftime('%d %b %Y, %H:%M'),
            _muted,
        ))
    story.append(Spacer(1, 6 * mm))

    # Items table
    data = [[
        '',
        Paragraph('Product', _head),
        Paragraph('Qty', ParagraphStyle('qh', parent=_head, alignment=TA_CENTER)),
        Paragraph('Unit Price (KES)', _head_right),
        Paragraph('Total (KES)', _head_right),
    ]]
    for line in lines:
        img = _scaled_image(_image_source(line['product']))
        product_cell = [
            Paragraph(line['name'], _cell),
            Paragraph(
                line.get('store_name') or line['product'].store.name,
                _cell_store,
            ),
        ]
        data.append([
            img or '',
            product_cell,
            Paragraph(str(line['quantity']), _qty),
            Paragraph('{:,.2f}'.format(line['unit_price']), _money),
            Paragraph('{:,.2f}'.format(line['line_total']), _money),
        ])

    # Totals breakdown (orders only — shipping/tax/discount)
    summary_rows = []
    if order is not None:
        summary_rows.append(('Subtotal (KES)', order.subtotal))
        if order.shipping_total:
            summary_rows.append(('Shipping (KES)', order.shipping_total))
        if order.tax_total:
            summary_rows.append(('Tax (KES)', order.tax_total))
        if order.discount_total:
            summary_rows.append(('Discount (KES)', -order.discount_total))

    first_summary_row = len(data)
    for label, value in summary_rows:
        data.append([
            '', '', '',
            Paragraph(label, _money),
            Paragraph('{:,.2f}'.format(value), _money),
        ])

    last_row = len(data)
    data.append([
        '', '', '',
        Paragraph('Grand Total (KES)', _total_label),
        Paragraph('{:,.2f}'.format(total), _total_value),
    ])

    table = Table(
        data,
        colWidths=[20 * mm, 84 * mm, 16 * mm, 27 * mm, 27 * mm],
        repeatRows=1,
        style=TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), SECONDARY),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ROWBACKGROUNDS', (0, 1), (-1, first_summary_row - 1),
             [colors.white, ROW_TINT]),
            ('LINEBELOW', (0, 0), (-1, 0), 1, SECONDARY),
            ('LINEBELOW', (0, 1), (-1, first_summary_row - 1), 0.5, BORDER),
            ('LINEABOVE', (0, last_row), (-1, last_row), 1.5, PRIMARY),
            ('BACKGROUND', (0, last_row), (-1, last_row), ROW_TINT),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]),
    )
    story.append(table)

    if surcharge_applied:
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph(
            '* Prices include a 20%% adjustment for orders below the '
            'KES %s minimum order amount.'
            % '{:,.0f}'.format(
                getattr(settings, 'MINIMUM_ORDER_PRICE', 5000)
            ),
            _note,
        ))

    story.append(Spacer(1, 10 * mm))
    if order is not None:
        footer_note = (
            'Good Price Wholesale Suppliers &bull; WhatsApp +254 728 288 643'
        )
    else:
        footer_note = (
            'Good Price Wholesale Suppliers &bull; WhatsApp +254 728 288 643<br/>'
            'This is an order request summary — final prices and availability '
            'are confirmed by the seller.'
        )
    story.append(Paragraph(footer_note, _muted))

    doc.build(story)
    return buffer.getvalue()


def _order_customer_lines(order):
    """Customer name/contact lines for the order-mode header."""
    bits = []
    user = order.user
    name = user.get_full_name() if user else ''
    contact = (
        (user.phone_number if user else None)
        or order.guest_phone
        or order.guest_email
        or ''
    )
    if name:
        bits.append('Customer: %s' % name)
    if contact:
        bits.append('Contact: %s' % contact)
    return bits


def order_lines_from_order(order):
    """Build pdf line dicts from an order's stored items (exact prices)."""
    return [
        {
            'product': item.product,
            'variant': item.variant,
            'name': item.get_full_product_name(),
            'store_name': item.store.name,
            'quantity': item.quantity,
            'unit_price': item.unit_price,
            'line_total': item.total_price,
        }
        for item in order.items.select_related('product', 'variant', 'store')
    ]
