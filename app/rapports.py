"""Requêtes de reporting et exports."""
import csv
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import func, select

from . import db
from .filters import MOIS
from .models import FAMILLES, TYPES, TYPES_TRANSFERT, Categorie, Compte, Description, Fournisseur, Paiement

GROUPES = {
    "categorie": "Catégorie",
    "compte": "Compte",
    "fournisseur": "Fournisseur",
    "description": "Description",
    "type": "Type",
    "mois": "Mois",
    "annee": "Année",
}
TEMPORELS = ("mois", "annee")
MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin",
               "juil.", "août", "sept.", "oct.", "nov.", "déc."]


@dataclass
class Filtres:
    debut: date | None = None
    fin: date | None = None
    compte_id: int | None = None
    fournisseur_id: int | None = None
    categorie_id: int | None = None
    type: str = ""
    devise: str = ""      # "" = tout en CHF, "CHF" = seulement CHF, "EUR" = seulement EUR (en EUR)
    statut: str = ""      # "" = tous, "valide" = validés seulement
    mouvement: str = "depenses"  # depenses | revenus | transferts
    famille: str = ""     # clé de FAMILLES ou ""

    @property
    def unite(self) -> str:
        return "EUR" if self.devise == "EUR" else "CHF"


def expression_montant(f: Filtres):
    if f.devise == "EUR":
        return Paiement.montant
    return func.coalesce(Paiement.montant_chf, 0)


def appliquer_filtres(q, f: Filtres, avec_periode: bool = True):
    q = q.where(Paiement.supprime.is_(False))
    if f.mouvement == "revenus":
        q = q.where(Paiement.sens == "credit")
    elif f.mouvement == "transferts":
        q = q.where(Paiement.type.in_(TYPES_TRANSFERT))
    else:  # dépenses : sorties d'argent, sans les transferts vers ses propres comptes
        q = q.where(Paiement.sens == "debit", Paiement.type.not_in(TYPES_TRANSFERT))
    if f.famille in FAMILLES:
        q = q.where(Paiement.type.in_(FAMILLES[f.famille][1]))
    if avec_periode and f.debut:
        q = q.where(Paiement.date >= f.debut)
    if avec_periode and f.fin:
        q = q.where(Paiement.date <= f.fin)
    if f.compte_id:
        q = q.where(Paiement.compte_id == f.compte_id)
    if f.fournisseur_id:
        q = q.where(Paiement.fournisseur_id == f.fournisseur_id)
    if f.categorie_id:
        q = q.where(Paiement.categorie_id == f.categorie_id)
    if f.type:
        q = q.where(Paiement.type == f.type)
    if f.devise:
        q = q.where(Paiement.devise == f.devise)
    if f.statut == "valide":
        q = q.where(Paiement.statut == "valide")
    return q


def _colonne(groupe: str):
    """(expression SQL de regroupement, jointure nécessaire)"""
    if groupe == "categorie":
        return func.coalesce(Categorie.nom, "(à classer)"), (Categorie, Paiement.categorie_id == Categorie.id)
    if groupe == "compte":
        return Compte.nom, (Compte, Paiement.compte_id == Compte.id)
    if groupe == "fournisseur":
        return func.coalesce(Fournisseur.nom, "(sans fournisseur)"), (
            Fournisseur, Paiement.fournisseur_id == Fournisseur.id)
    if groupe == "description":
        return func.coalesce(Description.libelle, "(sans description)"), (
            Description, Paiement.description_id == Description.id)
    if groupe == "type":
        return Paiement.type, None
    if groupe == "mois":
        return func.to_char(Paiement.date, "YYYY-MM"), None
    if groupe == "annee":
        return func.to_char(Paiement.date, "YYYY"), None
    raise ValueError(groupe)


def libelle_groupe(groupe: str, valeur) -> str:
    if groupe == "type":
        return TYPES.get(valeur, valeur)
    if groupe == "mois" and valeur:
        annee, mois = valeur.split("-")
        return f"{MOIS[int(mois) - 1].capitalize()} {annee}"
    return valeur


def synthese(f: Filtres, groupe1: str, groupe2: str | None = None) -> dict:
    groupes = [g for g in (groupe1, groupe2) if g]
    colonnes, jointures = [], []
    for g in groupes:
        col, j = _colonne(g)
        colonnes.append(col)
        if j:
            jointures.append(j)
    montant = func.sum(expression_montant(f))
    q = select(*colonnes, montant, func.count(Paiement.id)).select_from(Paiement)
    for modele, cond in jointures:
        q = q.outerjoin(modele, cond)
    q = appliquer_filtres(q, f).group_by(*colonnes)
    # ordre : temporel chronologique, sinon montant décroissant
    if groupe1 in TEMPORELS:
        q = q.order_by(*colonnes)
    else:
        q = q.order_by(colonnes[0], *colonnes[1:]) if groupe2 else q.order_by(montant.desc())

    lignes = []
    for row in db.session.execute(q):
        valeurs = list(row[: len(groupes)])
        lignes.append({
            "groupes": [libelle_groupe(g, v) for g, v in zip(groupes, valeurs)],
            "total": Decimal(row[-2] or 0),
            "nombre": row[-1],
        })

    # données du graphique : total par groupe principal
    par_groupe1: dict[str, Decimal] = {}
    for l in lignes:
        par_groupe1[l["groupes"][0]] = par_groupe1.get(l["groupes"][0], Decimal(0)) + l["total"]
    if groupe2 and groupe1 not in TEMPORELS:
        par_groupe1 = dict(sorted(par_groupe1.items(), key=lambda kv: kv[1], reverse=True))

    return {
        "entetes": [GROUPES[g] for g in groupes],
        "lignes": lignes,
        "total": sum((l["total"] for l in lignes), Decimal(0)),
        "nombre": sum(l["nombre"] for l in lignes),
        "graphique": {
            "type": "temps" if groupe1 in TEMPORELS else "categories",
            "labels": list(par_groupe1.keys()),
            "series": [{"nom": f.unite, "valeurs": [float(v) for v in par_groupe1.values()]}],
        },
    }


def _ecart(a: Decimal, b: Decimal):
    delta = a - b
    pct = float(delta / b * 100) if b else None
    return delta, pct


def comparaison_mensuelle(f: Filtres, annee: int, annee_ref: int) -> dict:
    """Mois par mois : année choisie contre année de référence."""
    mois_col = func.extract("month", Paiement.date)
    annee_col = func.extract("year", Paiement.date)
    q = (
        select(annee_col, mois_col, func.sum(expression_montant(f)))
        .where(annee_col.in_([annee, annee_ref]))
        .group_by(annee_col, mois_col)
    )
    q = appliquer_filtres(q, f, avec_periode=False)
    totaux = {(int(a), int(m)): Decimal(t or 0) for a, m, t in db.session.execute(q)}
    lignes = []
    for m in range(1, 13):
        a, b = totaux.get((annee, m), Decimal(0)), totaux.get((annee_ref, m), Decimal(0))
        delta, pct = _ecart(a, b)
        lignes.append({"libelle": MOIS[m - 1].capitalize(), "a": a, "b": b, "delta": delta, "pct": pct})
    total_a = sum((l["a"] for l in lignes), Decimal(0))
    total_b = sum((l["b"] for l in lignes), Decimal(0))
    delta, pct = _ecart(total_a, total_b)
    return {
        "entete": "Mois", "col_a": str(annee), "col_b": str(annee_ref),
        "lignes": lignes,
        "total": {"a": total_a, "b": total_b, "delta": delta, "pct": pct},
        "graphique": {
            "type": "temps",
            "labels": MOIS_COURTS,
            "series": [
                {"nom": str(annee_ref), "valeurs": [float(l["b"]) for l in lignes]},
                {"nom": str(annee), "valeurs": [float(l["a"]) for l in lignes]},
            ],
        },
    }


def comparaison_annuelle(f: Filtres, annee_debut: int, annee_fin: int) -> dict:
    """Année par année, chaque année comparée à la précédente."""
    if annee_debut > annee_fin:
        annee_debut, annee_fin = annee_fin, annee_debut
    annee_col = func.extract("year", Paiement.date)
    q = (
        select(annee_col, func.sum(expression_montant(f)))
        .where(annee_col.between(annee_debut - 1, annee_fin))
        .group_by(annee_col)
    )
    q = appliquer_filtres(q, f, avec_periode=False)
    totaux = {int(a): Decimal(t or 0) for a, t in db.session.execute(q)}
    lignes = []
    for a in range(annee_debut, annee_fin + 1):
        courant, precedent = totaux.get(a, Decimal(0)), totaux.get(a - 1, Decimal(0))
        delta, pct = _ecart(courant, precedent)
        lignes.append({"libelle": str(a), "a": courant, "b": precedent, "delta": delta, "pct": pct})
    return {
        "entete": "Année", "col_a": "Total", "col_b": "Année précédente",
        "lignes": lignes,
        "total": None,
        "graphique": {
            "type": "temps",
            "labels": [l["libelle"] for l in lignes],
            "series": [{"nom": f.unite, "valeurs": [float(l["a"]) for l in lignes]}],
        },
    }


# --------------------------------------------------------------------------- exports

def tableau_export(resultat: dict, mode: str, unite: str) -> tuple[list[str], list[list]]:
    """Transforme un résultat en (en-têtes, lignes) pour CSV / Excel."""
    if mode == "synthese":
        entetes = resultat["entetes"] + ["Nombre", f"Total {unite}"]
        lignes = [l["groupes"] + [l["nombre"], l["total"]] for l in resultat["lignes"]]
        lignes.append(["Total"] + [""] * (len(resultat["entetes"]) - 1)
                      + [resultat["nombre"], resultat["total"]])
        return entetes, lignes
    entetes = [resultat["entete"], f"{resultat['col_a']} ({unite})", f"{resultat['col_b']} ({unite})",
               f"Écart {unite}", "Écart %"]
    lignes = [[l["libelle"], l["a"], l["b"], l["delta"],
               round(l["pct"], 1) if l["pct"] is not None else ""] for l in resultat["lignes"]]
    if resultat.get("total"):
        t = resultat["total"]
        lignes.append(["Total", t["a"], t["b"], t["delta"], round(t["pct"], 1) if t["pct"] is not None else ""])
    return entetes, lignes


def export_csv(entetes, lignes) -> bytes:
    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";")  # ";" : Excel suisse/français l'ouvre directement
    w.writerow(entetes)
    for l in lignes:
        w.writerow([f"{v:.2f}" if isinstance(v, Decimal) else v for v in l])
    return ("﻿" + sortie.getvalue()).encode("utf-8")


def export_xlsx(entetes, lignes, titre: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = titre[:31]
    ws.append(entetes)
    for c in ws[1]:
        c.font = Font(bold=True)
    for l in lignes:
        ws.append([float(v) if isinstance(v, Decimal) else v for v in l])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if isinstance(c.value, float):
                c.number_format = "#,##0.00"
    for i, _ in enumerate(entetes, start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = 22
    if lignes and lignes[-1] and lignes[-1][0] == "Total":
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
    sortie = io.BytesIO()
    wb.save(sortie)
    return sortie.getvalue()
