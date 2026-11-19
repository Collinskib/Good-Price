from urllib.parse import quote
from decimal import Decimal

from django import template
from django.conf import settings
from django.urls import reverse


register = template.Library()

DEFAULT_WHATSAPP_NUMBER = '254728288643'

# Multiplier applied to orders below the minimum order amount. Shared by the
# WhatsApp message builders and the on-the-fly order PDF so totals always match.
MIN_ORDER_MULTIPLIER = Decimal('1.20')


def _build_whatsapp_url(message, phone_number=None):
    phone_number = phone_number or DEFAULT_WHATSAPP_NUMBER
    encoded_message = quote(message, safe='')
    return f"https://wa.me/{phone_number}?text={encoded_message}"


def _min_order_price():
    return getattr(settings, 'MINIMUM_ORDER_PRICE', 5000)


def quote_rows(rows):
    """
    Price a list of (product, variant, quantity, base_unit_price) rows using
    the below-minimum-order multiplier. Returns (lines, total, surcharge_applied)
    where each line is a dict: product, variant, name, quantity, unit_price,
    line_total. Shared by the WhatsApp message builders and the order PDF view
    so both always calculate the same numbers.
    """
    rows = list(rows)
    base_subtotal = sum(
        (base_price * quantity for _p, _v, quantity, base_price in rows),
        Decimal('0'),
    )
    multiplier = (
        MIN_ORDER_MULTIPLIER
        if base_subtotal < _min_order_price()
        else Decimal('1')
    )

    lines = []
    total = Decimal('0')
    for product, variant, quantity, base_price in rows:
        unit_price = (base_price * multiplier).quantize(Decimal('0.01'))
        line_total = (unit_price * quantity).quantize(Decimal('0.01'))
        total += line_total
        lines.append({
            'product': product,
            'variant': variant,
            'name': f'{product.name} - {variant.name}' if variant else product.name,
            'store_name': product.store.name,
            'quantity': quantity,
            'unit_price': unit_price,
            'line_total': line_total,
        })
    return lines, total, multiplier != 1


def format_order_items_param(rows):
    """
    Encode (product_id, variant_id_or_None, quantity) rows into the compact
    'pid:vid:qty,pid:vid:qty' format used by the order PDF link. A variant id
    of 0 means "no variant".
    """
    return ','.join(f'{pid}:{vid or 0}:{qty}' for pid, vid, qty in rows)


def parse_order_items_param(raw, max_items=30):
    """
    Parse an 'pid:vid:qty,...' items parameter back into
    [(product_id, variant_id_or_None, quantity), ...].
    Raises ValueError on malformed input.
    """
    raw = (raw or '').strip()
    if not raw:
        return []
    parsed = []
    for chunk in raw.split(',')[:max_items]:
        try:
            pid_s, vid_s, qty_s = chunk.split(':')
            pid, vid, qty = int(pid_s), int(vid_s), int(qty_s)
        except (ValueError, AttributeError):
            raise ValueError(f'Malformed items chunk: {chunk!r}')
        if pid <= 0 or vid < 0 or qty <= 0:
            raise ValueError(f'Invalid items chunk: {chunk!r}')
        parsed.append((pid, vid or None, qty))
    return parsed


def _order_pdf_link(request, rows):
    """
    Absolute URL of the on-the-fly order PDF for (product_id, variant_id,
    quantity) rows. Returns None without a request (can't build absolute URL).
    """
    if not request:
        return None
    path = reverse('orders:order_pdf')
    return request.build_absolute_uri(
        f'{path}?items={format_order_items_param(rows)}'
    )


def build_product_whatsapp_url(product, request=None, variant=None):
    """
    Build a WhatsApp "click to chat" link with a warm, prefilled message
    about the given product (and optional variant). Shows only the price
    tier the current user is eligible for (retail or wholesale).
    """
    product_name = variant.name if variant else product.name
    store_name = product.store.name
    product_url = reverse(
        'catalog:product_detail',
        kwargs={'store_slug': product.store.slug, 'product_slug': product.slug}
    )
    if request:
        product_url = request.build_absolute_uri(product_url)

    # Wholesale is the only displayed price tier.
    base_price = (
        variant.get_price('wholesale') if variant
        else product.get_price('wholesale')
    )
    min_qty = product.wholesale_minimum_quantity or 1
    lines, minimum_total, _ = quote_rows([
        (product, variant, min_qty, base_price)
    ])
    price = lines[0]['unit_price']

    message = (
        f"Hi! I came across \"{product_name}\" from {store_name} on "
        f"Good Price Wholesale Suppliers and I am very interested in placing an order.\n\n"
        f"Product: {product_url}\n"
        f"Price per unit: KES {price}\n"
        f"Minimum order: {min_qty} (total KES {minimum_total})"
    )

    message += (
        "\n\nCould you please confirm availability and share the best deal you can offer?"
    )

    pdf_link = _order_pdf_link(request, [(
        product.id, variant.id if variant else None, min_qty
    )])
    if pdf_link:
        message += f"\n\nOrder details (PDF): {pdf_link}"

    return _build_whatsapp_url(message)


def build_cart_whatsapp_url(cart, request=None):
    """
    Build a WhatsApp link listing the cart's currently selected items and
    their total. Applies the same below-minimum surcharge used at checkout.
    """
    items = [
        item for item in
        cart.items.select_related('product', 'variant', 'store')
        if item.selected_for_checkout
    ]
    if not items:
        return None

    lines, total, _ = quote_rows([
        (item.product, item.variant, item.quantity, item.price)
        for item in items
    ])

    item_lines = '\n'.join(
        f"- {line['quantity']}x {line['name']} "
        f"@ KES {line['unit_price']} = KES {line['line_total']}"
        for line in lines
    )

    message = (
        "Hi! I'd like to place an order on Good Price Wholesale Suppliers.\n\n"
        f"Items:\n{item_lines}\n\n"
        f"Total: KES {total}"
    )

    pdf_link = _order_pdf_link(request, [
        (item.product_id, item.variant_id, item.quantity) for item in items
    ])
    if pdf_link:
        message += f"\n\nOrder details (PDF): {pdf_link}"

    message += "\n\nPlease confirm availability and delivery details."
    return _build_whatsapp_url(message)


def build_order_whatsapp_url(order, request=None, purpose='bank'):
    """
    Build a WhatsApp link for an order.

    - purpose='bank' asks the seller for bank details.
    - purpose='wholesale' requests wholesale order approval.
    """
    items_text = '\n'.join(
        f"- {item.quantity}x {item.get_full_product_name()} @ KES {item.unit_price} = KES {item.total_price}"
        for item in order.items.all()
    )

    if purpose == 'wholesale':
        message = (
            f"Hi, I placed order {order.order_number} (KES {order.total}) for wholesale.\n\n"
            f"Items:\n{items_text}\n\n"
            f"Please review and approve my order."
        )
    else:
        message = (
            f"Hi, I placed order {order.order_number} (KES {order.total}).\n\n"
            f"Items:\n{items_text}\n\n"
            f"I would like to pay via bank transfer. Please share your bank details."
        )

    if request:
        pdf_link = request.build_absolute_uri(
            reverse(
                'orders:order_pdf_by_number',
                kwargs={'order_number': order.order_number},
            )
        )
        message += f"\n\nOrder details (PDF): {pdf_link}"

    return _build_whatsapp_url(message)


@register.simple_tag
def whatsapp_url(product, request=None, variant=None):
    """Template tag wrapper for build_product_whatsapp_url."""
    return build_product_whatsapp_url(product, request=request, variant=variant)


@register.simple_tag
def order_whatsapp_url(order, request=None, purpose='bank'):
    """Template tag wrapper for build_order_whatsapp_url."""
    return build_order_whatsapp_url(order, request=request, purpose=purpose)
