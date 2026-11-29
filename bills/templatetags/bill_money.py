from django import template

from bills.forms import CURRENCY_PLACES

register = template.Library()


@register.filter
def money(amount, currency):
    places = CURRENCY_PLACES[currency]
    if not places:
        return "Rp" + f"{amount:,}".replace(",", ".")
    whole, fraction = divmod(amount, 10**places)
    return f"{currency} {whole:,}.{fraction:0{places}d}"
