"""Règles métier : saisie, ordres permanents, validation, historique."""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from . import db
from .filters import date_fr, montant as fmt_montant
from .models import (
    DEVISES, TYPES, Categorie, Compte, Description, Fournisseur, OrdrePermanent,
    Paiement, PaiementHistorique, maintenant,
)


class ErreurValidation(Exception):
    def __init__(self, erreurs: dict[str, str]):
        super().__init__("; ".join(erreurs.values()))
        self.erreurs = erreurs


# --------------------------------------------------------------------------- périodes

def premier_du_mois(d: date) -> date:
    return d.replace(day=1)


def dernier_du_mois(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def mois_suivant(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def mois_precedent(d: date) -> date:
    return date(d.year - (d.month == 1), (d.month - 2) % 12 + 1, 1)


def parse_mois(texte: str | None) -> date:
    """'2026-11' -> date(2026, 11, 1); mois courant si vide ou invalide."""
    try:
        annee, mois = (int(x) for x in (texte or "").split("-")[:2])
        return date(annee, mois, 1)
    except (ValueError, TypeError):
        return premier_du_mois(date.today())


def parse_montant(texte) -> Decimal | None:
    if texte is None:
        return None
    texte = str(texte).strip().replace("'", "").replace("’", "").replace(" ", "").replace(",", ".")
    if not texte:
        return None
    try:
        return Decimal(texte).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(texte)


def parse_date(texte: str | None) -> date | None:
    if not texte:
        return None
    texte = texte.strip()
    try:
        if "." in texte:
            j, m, a = (int(x) for x in texte.split("."))
            return date(a, m, j)
        return date.fromisoformat(texte)
    except ValueError:
        raise ValueError(texte)


# --------------------------------------------------------------------------- saisie

@dataclass
class DonneesPaiement:
    date: date | None = None
    montant: Decimal | None = None
    devise: str = "CHF"
    montant_chf: Decimal | None = None
    compte_id: int | None = None
    fournisseur_id: int | None = None
    categorie_id: int | None = None
    description_id: int | None = None
    type: str = "manuel"
    erreurs: dict = field(default_factory=dict)


def _int(valeur):
    try:
        return int(valeur) if valeur not in (None, "") else None
    except ValueError:
        return None


def lire_formulaire_paiement(form) -> DonneesPaiement:
    d = DonneesPaiement()
    e = d.erreurs
    try:
        d.date = parse_date(form.get("date"))
    except ValueError:
        e["date"] = "Date invalide."
    if not d.date and "date" not in e:
        e["date"] = "La date est obligatoire."

    try:
        d.montant = parse_montant(form.get("montant"))
    except ValueError:
        e["montant"] = "Montant invalide."
    if "montant" not in e and (d.montant is None or d.montant <= 0):
        e["montant"] = "Le montant doit être supérieur à 0."

    d.devise = form.get("devise") or "CHF"
    if d.devise not in DEVISES:
        e["devise"] = "Devise inconnue."

    if d.devise == "EUR":
        try:
            d.montant_chf = parse_montant(form.get("montant_chf"))
        except ValueError:
            e["montant_chf"] = "Montant CHF invalide."
        if "montant_chf" not in e and (d.montant_chf is None or d.montant_chf <= 0):
            e["montant_chf"] = "Indiquez le montant en CHF (visible dans votre e-banking)."
    else:
        d.montant_chf = d.montant

    d.compte_id = _int(form.get("compte_id"))
    d.fournisseur_id = _int(form.get("fournisseur_id"))
    d.categorie_id = _int(form.get("categorie_id"))
    d.description_id = _int(form.get("description_id"))
    d.type = form.get("type") or "manuel"

    if not d.compte_id or not db.session.get(Compte, d.compte_id):
        e["compte_id"] = "Choisissez un compte."
    if not d.fournisseur_id or not db.session.get(Fournisseur, d.fournisseur_id):
        e["fournisseur_id"] = "Choisissez un fournisseur."
    if not d.categorie_id or not db.session.get(Categorie, d.categorie_id):
        e["categorie_id"] = "Choisissez une catégorie."
    # description facultative ; si elle est choisie, elle doit correspondre au fournisseur + catégorie
    desc = db.session.get(Description, d.description_id) if d.description_id else None
    if d.description_id and not desc:
        e["description_id"] = "Description inconnue."
    elif desc and (desc.fournisseur_id, desc.categorie_id) != (d.fournisseur_id, d.categorie_id):
        e["description_id"] = "Cette description n'appartient pas à ce fournisseur et cette catégorie."
    if d.type not in TYPES:
        e["type"] = "Type inconnu."
    return d


CHAMPS_SUIVIS = [
    ("date", "Date"),
    ("montant", "Montant"),
    ("devise", "Devise"),
    ("montant_chf", "Montant CHF"),
    ("compte_id", "Compte"),
    ("fournisseur_id", "Fournisseur"),
    ("categorie_id", "Catégorie"),
    ("description_id", "Description"),
    ("type", "Type"),
]

_MODELES_FK = {
    "compte_id": Compte,
    "fournisseur_id": Fournisseur,
    "categorie_id": Categorie,
    "description_id": Description,
}


def _lisible(champ: str, valeur) -> str:
    if valeur is None:
        return ""
    if champ in _MODELES_FK:
        obj = db.session.get(_MODELES_FK[champ], valeur)
        return obj.nom if obj else str(valeur)
    if champ == "date":
        return date_fr(valeur)
    if champ in ("montant", "montant_chf"):
        return fmt_montant(valeur)
    if champ == "type":
        return TYPES.get(valeur, valeur)
    return str(valeur)


def _normaliser(champ, valeur):
    if champ in ("montant", "montant_chf") and valeur is not None:
        return Decimal(valeur).quantize(Decimal("0.01"))
    return valeur


def creer_paiement(d: DonneesPaiement) -> Paiement:
    if d.erreurs:
        raise ErreurValidation(d.erreurs)
    p = Paiement(source="saisie", statut="brouillon")
    for champ, _ in CHAMPS_SUIVIS:
        setattr(p, champ, getattr(d, champ))
    db.session.add(p)
    db.session.commit()
    return p


def modifier_paiement(p: Paiement, d: DonneesPaiement, note: str | None) -> Paiement:
    """Brouillon : modification libre. Validé : note obligatoire + historique + marqueur."""
    erreurs = dict(d.erreurs)
    if p.supprime:
        erreurs["_"] = "Un paiement supprimé ne peut plus être modifié."
    note = (note or "").strip()
    if p.est_valide and not note:
        erreurs["note"] = "Une note est obligatoire pour modifier un paiement validé."
    if erreurs:
        raise ErreurValidation(erreurs)

    changements = {}
    for champ, libelle in CHAMPS_SUIVIS:
        avant, apres = _normaliser(champ, getattr(p, champ)), _normaliser(champ, getattr(d, champ))
        if avant != apres:
            changements[libelle] = {"avant": _lisible(champ, avant), "apres": _lisible(champ, apres)}
            setattr(p, champ, getattr(d, champ))

    if p.est_valide and changements:
        horodatage = maintenant()
        p.modifie = True
        p.modifie_le = horodatage
        db.session.add(PaiementHistorique(
            paiement=p, action="modification", date=horodatage,
            anciennes_valeurs=changements, note=note,
        ))
    db.session.commit()
    return p


def supprimer_paiement(p: Paiement, note: str | None) -> bool:
    """Brouillon : supprimé pour de bon. Validé : marqué supprimé, exclu des totaux.

    Retourne True si le paiement a été effacé de la base.
    """
    if p.supprime:
        raise ErreurValidation({"_": "Ce paiement est déjà supprimé."})
    note = (note or "").strip()
    if not p.est_valide and p.source != "import":
        db.session.delete(p)
        db.session.commit()
        return True
    # Une ligne importée n'est jamais effacée : on la garde (barrée) pour qu'un nouvel import ne la recrée pas.
    if p.est_valide and not note:
        raise ErreurValidation({"note": "Une note est obligatoire pour supprimer un paiement validé."})
    horodatage = maintenant()
    p.supprime = True
    p.supprime_le = horodatage
    p.modifie = True
    p.modifie_le = horodatage
    db.session.add(PaiementHistorique(
        paiement=p, action="suppression", date=horodatage,
        anciennes_valeurs={
            libelle: {"avant": _lisible(champ, getattr(p, champ)), "apres": ""}
            for champ, libelle in CHAMPS_SUIVIS
        },
        note=note or "Ligne importée supprimée (brouillon).",
    ))
    db.session.commit()
    return False


def classer_transaction(p: Paiement, categorie_id, fournisseur_id, description_id, note: str | None,
                        memoriser: bool = True) -> Paiement:
    """Change la catégorie / le fournisseur / la description d'une transaction (surtout importée)."""
    from .importation import _memoriser, cle_marchand, classer as classer_libelle

    erreurs = {}
    if p.supprime:
        erreurs["_"] = "Une transaction supprimée ne peut plus être modifiée."
    if categorie_id and not db.session.get(Categorie, categorie_id):
        erreurs["categorie_id"] = "Catégorie inconnue."
    if not categorie_id and p.source == "saisie":
        erreurs["categorie_id"] = "Choisissez une catégorie."
    if fournisseur_id and not db.session.get(Fournisseur, fournisseur_id):
        erreurs["fournisseur_id"] = "Fournisseur inconnu."
    desc = db.session.get(Description, description_id) if description_id else None
    if description_id and not desc:
        erreurs["description_id"] = "Description inconnue."
    elif desc and (desc.fournisseur_id, desc.categorie_id) != (fournisseur_id, categorie_id):
        erreurs["description_id"] = "Cette description n'appartient pas à ce fournisseur et cette catégorie."
    note = (note or "").strip()
    if p.est_valide and not note:
        erreurs["note"] = "Une note est obligatoire pour modifier une transaction validée."
    if erreurs:
        raise ErreurValidation(erreurs)

    d = DonneesPaiement(
        date=p.date, montant=p.montant, devise=p.devise, montant_chf=p.montant_chf, compte_id=p.compte_id,
        fournisseur_id=fournisseur_id, categorie_id=categorie_id, description_id=description_id, type=p.type,
    )
    # modifier_paiement exige les champs d'une saisie ; ici on contrôle nous-mêmes
    changements = {}
    for champ in ("categorie_id", "fournisseur_id", "description_id"):
        libelle = dict(CHAMPS_SUIVIS)[champ]
        avant, apres = getattr(p, champ), getattr(d, champ)
        if avant != apres:
            changements[libelle] = {"avant": _lisible(champ, avant), "apres": _lisible(champ, apres)}
            setattr(p, champ, apres)
    if p.est_valide and changements:
        horodatage = maintenant()
        p.modifie, p.modifie_le = True, horodatage
        db.session.add(PaiementHistorique(paiement=p, action="modification", date=horodatage,
                                          anciennes_valeurs=changements, note=note))
    if memoriser and categorie_id and p.libelle_banque and p.type not in ("arrondi", "transfert"):
        _type, marchand = classer_libelle(p.libelle_banque.split(" No carte")[0], p.sens)
        _memoriser(cle_marchand(marchand), categorie_id, fournisseur_id)
    db.session.commit()
    return p


# --------------------------------------------------------------------------- mois

def paiements_du_mois(mois: date, types=None) -> list[Paiement]:
    q = select(Paiement).where(Paiement.date >= mois, Paiement.date <= dernier_du_mois(mois))
    if types:
        q = q.where(Paiement.type.in_(types))
    return db.session.scalars(q.order_by(Paiement.date, Paiement.id)).all()


def ordres_actifs_pour(mois: date) -> list[OrdrePermanent]:
    return db.session.scalars(
        select(OrdrePermanent)
        .where(
            OrdrePermanent.actif.is_(True),
            OrdrePermanent.mois_debut <= mois,
            (OrdrePermanent.mois_fin.is_(None)) | (OrdrePermanent.mois_fin >= mois),
        )
        .order_by(OrdrePermanent.jour_du_mois, OrdrePermanent.id)
    ).all()


def generer_ordres_permanents(mois: date) -> tuple[int, int]:
    """Crée les paiements du mois depuis les ordres actifs. Retourne (créés, déjà présents)."""
    mois = premier_du_mois(mois)
    fin = dernier_du_mois(mois)
    deja = set(db.session.scalars(
        select(Paiement.ordre_permanent_id).where(
            Paiement.ordre_permanent_id.is_not(None),
            Paiement.date >= mois, Paiement.date <= fin,
        )
    ))
    crees = ignores = 0
    for o in ordres_actifs_pour(mois):
        if o.id in deja:
            ignores += 1
            continue
        db.session.add(Paiement(
            date=mois.replace(day=min(o.jour_du_mois, fin.day)),
            montant=o.montant,
            devise=o.devise,
            montant_chf=o.montant if o.devise == "CHF" else None,
            compte_id=o.compte_id,
            fournisseur_id=o.fournisseur_id,
            categorie_id=o.categorie_id,
            description_id=o.description_id,
            type="ordre_permanent",
            ordre_permanent_id=o.id,
            statut="brouillon",
            source="saisie",
        ))
        crees += 1
    db.session.commit()
    return crees, ignores


def valider_mois(mois: date, types=None) -> int:
    brouillons = [p for p in paiements_du_mois(mois, types) if p.statut == "brouillon" and not p.supprime]
    incomplets = [p for p in brouillons if p.montant_chf is None]
    if incomplets:
        raise ErreurValidation({
            "montant_chf": f"{len(incomplets)} paiement(s) en EUR n'ont pas encore de montant CHF. "
                           "Complétez-les avant de valider le mois."
        })
    horodatage = maintenant()
    for p in brouillons:
        p.statut = "valide"
        p.valide_le = horodatage
    db.session.commit()
    return len(brouillons)
