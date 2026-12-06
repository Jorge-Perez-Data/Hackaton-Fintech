from django import template

register = template.Library()


@register.filter
def clp(value) -> str:
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError):
        return "$0"
    return "$" + f"{n:,}".replace(",", ".")
