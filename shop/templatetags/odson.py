from urllib.parse import quote

from django import template

register = template.Library()


@register.filter
def fcfa(value):
    """12500 -> « 12 500 FCFA »."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        return value
    return f"{value:,}".replace(",", " ") + " FCFA"


@register.filter
def phone_fmt(value):
    """70123456 -> « 70 12 34 56 »."""
    value = str(value or "")
    if len(value) == 8 and value.isdigit():
        return " ".join(value[i:i + 2] for i in range(0, 8, 2))
    return value


@register.filter
def urlquote(value):
    return quote(str(value))


@register.simple_tag
def wa_link(number, text=""):
    number = "".join(c for c in str(number) if c.isdigit())
    if len(number) == 8:
        number = "226" + number
    return f"https://wa.me/{number}?text={quote(text)}"

