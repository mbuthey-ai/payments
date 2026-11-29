"""Formats suisses / français pour l'affichage."""
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def montant(valeur) -> str:
    """1234.5 -> 1'234.50"""
    if valeur is None or valeur == "":
        return ""
    d = Decimal(str(valeur)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    signe = "-" if d < 0 else ""
    entier, dec = f"{abs(d):.2f}".split(".")
    groupes = []
    while len(entier) > 3:
        groupes.insert(0, entier[-3:])
        entier = entier[:-3]
    groupes.insert(0, entier)
    return f"{signe}{''.join([groupes[0]] + [chr(39) + g for g in groupes[1:]])}.{dec}"


def date_fr(valeur) -> str:
    if not valeur:
        return ""
    if isinstance(valeur, datetime):
        return valeur.strftime("%d.%m.%Y %H:%M")
    if isinstance(valeur, date):
        return valeur.strftime("%d.%m.%Y")
    return str(valeur)


def mois_fr(valeur: date) -> str:
    return f"{MOIS[valeur.month - 1].capitalize()} {valeur.year}"


def pourcentage(valeur) -> str:
    if valeur is None:
        return "–"
    return f"{valeur:+.1f} %".replace(".", ",")


def register_filters(app):
    app.jinja_env.filters["montant"] = montant
    app.jinja_env.filters["date_fr"] = date_fr
    app.jinja_env.filters["mois_fr"] = mois_fr
    app.jinja_env.filters["pourcentage"] = pourcentage
    app.jinja_env.globals["MOIS"] = MOIS
    from .models import TYPES
    app.jinja_env.globals["TYPES"] = TYPES
