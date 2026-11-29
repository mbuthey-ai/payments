"""Import des relevés CSV Raiffeisen : lecture, classement, rapprochement, enregistrement."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from . import db
from .models import (
    TYPES_PAIEMENTS, Categorie, Compte, Fournisseur, ImportLigne, ImportReleve, Paiement,
    RegleCategorie, maintenant,
)

ENTETES_RAIFFEISEN = ["IBAN", "Booked At", "Text", "Credit/Debit Amount", "Balance", "Valuta Date"]

# Catégories créées automatiquement si besoin
CATEGORIE_PAR_TYPE = {
    "retrait": "Retrait d'espèces",
    "arrondi": "Épargne (arrondis)",
    "transfert": "Transferts",
    "frais": "Frais bancaires",
    "revenu": "Revenus",
}

# Rapprochement : écart de date accepté (jours)
JOURS_SUR = 4       # même montant + date proche (+ fournisseur cohérent) -> rapproché automatiquement
JOURS_POSSIBLE = 15  # même montant mais date plus éloignée ou fournisseur différent -> à confirmer


class ErreurImport(Exception):
    pass


@dataclass
class LigneLue:
    iban: str
    date_comptable: date
    date: date
    texte: str            # première ligne du libellé
    texte_complet: str    # libellé avec les lignes de suite
    montant: Decimal      # CHF, positif, arrondi déduit
    sens: str
    arrondi: Decimal | None
    devise_origine: str | None
    montant_origine: Decimal | None
    type: str
    marchand: str
    cle_marchand: str
    empreinte: str = ""
    suite: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- lecture

def _decoder(contenu: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return contenu.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ErreurImport("Encodage du fichier non reconnu.")


def _decimal(texte: str) -> Decimal:
    return Decimal(texte.replace("'", "").replace("’", "").strip())


def _date_iso(texte: str) -> date:
    return datetime.strptime(texte.strip()[:10], "%Y-%m-%d").date()


RE_EUR = re.compile(r"\b([A-Z]{3}) ([\d'’]+(?:\.\d+)?), taux de change")
RE_ARRONDI = re.compile(r"arrondi de CHF ([\d'’]+(?:\.\d+)?)")
RE_CARTE = re.compile(r",?\s*No carte.*$")


def cle_marchand(nom: str) -> str:
    """'Coop-2425 Avenches' -> 'COOP AVENCHES' ; sert à retrouver la catégorie d'un marchand."""
    nom = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    nom = re.sub(r"[^A-Za-z]+", " ", nom).upper()
    mots = [m for m in nom.split() if len(m) > 1 or m in ("A",)]
    return " ".join(mots[:4])


def classer(texte: str, sens: str) -> tuple[str, str]:
    """Retourne (type, marchand) d'après le libellé Raiffeisen."""
    t = texte.strip()
    if t.startswith("Achat TWINT "):
        return "twint", t[len("Achat TWINT "):]
    if t.startswith("Paiement TWINT "):
        return "twint", t[len("Paiement TWINT "):]
    if t.startswith("Remboursement achat"):
        m = re.search(r"\d{2}:\d{2}\s+(.+?),\s*No carte", t)
        return "remboursement", (m.group(1) if m else t)
    if t.startswith("Achat "):
        reste = t[len("Achat "):]
        m = re.search(r"\s\d{2}\.\d{2}\.\d{4}", reste)
        return "carte", (reste[: m.start()] if m else RE_CARTE.sub("", reste)).strip()
    if t.startswith("Retrait"):
        m = re.search(r"Retrait au (.+?)\s\d{2}\.\d{2}\.\d{4}", t)
        return "retrait", (m.group(1) if m else t)
    if t.startswith("Ordre permanent "):
        return "ordre_permanent", t[len("Ordre permanent "):]
    if t.startswith("SEPA LSV"):
        reste = t[len("SEPA LSV"):].strip()
        return "prelevement", re.split(r"\s[A-Z]{3}\s[\d'.]+,|/", reste)[0].strip()
    if t.startswith("Transfert"):
        return "transfert", re.sub(r"^Transfert (sur|de)\s*", "", t)
    if t.startswith("Prix du paquet") or t.lower().startswith("frais"):
        return "frais", t
    if t.startswith("Paiement "):
        return "manuel", t[len("Paiement "):]
    if t.startswith("Crédit ") or t.startswith("Credit "):
        return "revenu", t.split(" ", 1)[1]
    return ("revenu" if sens == "credit" else "autre"), t


def lire_csv(contenu: bytes) -> list[LigneLue]:
    texte = _decoder(contenu)
    lecteur = csv.reader(io.StringIO(texte), delimiter=";")
    try:
        entetes = [h.strip() for h in next(lecteur)]
    except StopIteration:
        raise ErreurImport("Le fichier est vide.")
    if entetes[:4] != ENTETES_RAIFFEISEN[:4]:
        raise ErreurImport(
            "Ce fichier ne ressemble pas à un relevé CSV Raiffeisen "
            f"(colonnes attendues : {', '.join(ENTETES_RAIFFEISEN)})."
        )

    brutes: list[dict] = []
    for row in lecteur:
        if not any(c.strip() for c in row):
            continue
        row = row + [""] * (6 - len(row))
        if row[0].strip():
            brutes.append({"iban": row[0].strip(), "booked": row[1], "texte": row[2].strip(),
                           "montant": row[3], "suite": []})
        elif brutes:
            if row[2].strip():
                brutes[-1]["suite"].append(row[2].strip())

    lignes: list[LigneLue] = []
    vus: dict[str, int] = {}
    for b in brutes:
        try:
            valeur = _decimal(b["montant"])
            booked = _date_iso(b["booked"])
        except Exception:
            raise ErreurImport(f"Ligne illisible : {b['texte'][:80]}")
        sens = "credit" if valeur > 0 else "debit"
        total = abs(valeur)
        complet = " ".join([b["texte"]] + b["suite"])
        type_, marchand = classer(b["texte"], sens)

        # Date retenue : la date de comptabilisation, comme sur le relevé (la date d'achat reste dans le libellé)
        jour = booked

        arrondi = None
        m = RE_ARRONDI.search(complet)
        if m and sens == "debit":
            arrondi = _decimal(m.group(1))
            if arrondi <= 0 or arrondi >= total:
                arrondi = None
        devise = montant_dev = None
        m = RE_EUR.search(complet)
        if m and m.group(1) != "CHF":
            devise, montant_dev = m.group(1), _decimal(m.group(2))

        # empreinte stable : même ligne réimportée = même empreinte ; lignes identiques numérotées
        base = f"{b['iban']}|{booked.isoformat()}|{b['texte']}|{valeur}"
        n = vus.get(base, 0)
        vus[base] = n + 1
        empreinte = hashlib.sha1(f"{base}|{n}".encode()).hexdigest()

        lignes.append(LigneLue(
            iban=b["iban"], date_comptable=booked, date=jour, texte=b["texte"], texte_complet="\n".join([b["texte"]] + b["suite"]),
            montant=total - (arrondi or 0), sens=sens, arrondi=arrondi, devise_origine=devise,
            montant_origine=montant_dev, type=type_, marchand=marchand[:200],
            cle_marchand=cle_marchand(marchand), empreinte=empreinte, suite=b["suite"],
        ))
    if not lignes:
        raise ErreurImport("Aucune opération trouvée dans le fichier.")
    return lignes


# --------------------------------------------------------------------------- suggestions

def categorie_systeme(nom: str) -> Categorie:
    cat = db.session.scalar(select(Categorie).where(func.lower(Categorie.nom) == nom.lower()))
    if not cat:
        cat = Categorie(nom=nom)
        db.session.add(cat)
        db.session.flush()
    return cat


def regle_pour(cle: str) -> RegleCategorie | None:
    if not cle:
        return None
    regle = db.session.scalar(select(RegleCategorie).where(RegleCategorie.cle_marchand == cle))
    if regle:
        return regle
    premier = cle.split()[0]
    if len(premier) < 3:
        return None
    return db.session.scalar(
        select(RegleCategorie)
        .where((RegleCategorie.cle_marchand == premier) | RegleCategorie.cle_marchand.like(premier + " %"))
        .order_by(RegleCategorie.updated_at.desc())
    )


def fournisseur_pour(marchand: str) -> Fournisseur | None:
    """Fournisseur existant dont le nom correspond au marchand (pour les paiements et ordres)."""
    cle = cle_marchand(marchand)
    if not cle:
        return None
    for f in db.session.scalars(select(Fournisseur)):
        cf = cle_marchand(f.nom)
        if cf and (cle.startswith(cf) or cf.startswith(cle)):
            return f
    return None


def _noms_proches(a: str, b: str) -> bool:
    ma = set(cle_marchand(a).split())
    mb = set(cle_marchand(b).split())
    return bool(ma & mb)


# --------------------------------------------------------------------------- rapprochement

def candidats(compte_id: int, l: LigneLue, deja_pris: set[int]) -> list[tuple[Paiement, int]]:
    """Paiements saisis (pas encore rapprochés) de même montant, avec l'écart de date en jours."""
    rows = db.session.scalars(
        select(Paiement).where(
            Paiement.compte_id == compte_id,
            Paiement.source == "saisie",
            Paiement.supprime.is_(False),
            Paiement.empreinte.is_(None),
            Paiement.sens == l.sens,
            Paiement.montant_chf == l.montant + (l.arrondi or 0),
            Paiement.date.between(l.date - timedelta(days=JOURS_POSSIBLE), l.date + timedelta(days=JOURS_POSSIBLE)),
        )
    ).all()
    res = [(p, abs((p.date - l.date).days)) for p in rows if p.id not in deja_pris]
    return sorted(res, key=lambda x: x[1])


def preparer_import(nom_fichier: str, contenu: bytes, compte_id: int | None) -> ImportReleve:
    lignes = lire_csv(contenu)
    iban = lignes[0].iban
    iban_norm = iban.replace(" ", "").upper()
    compte = None
    if compte_id:
        compte = db.session.get(Compte, compte_id)
    if not compte:
        compte = db.session.scalar(select(Compte).where(func.replace(func.upper(Compte.iban), " ", "") == iban_norm))
    if not compte:
        raise ErreurImport(f"Aucun compte n'a l'IBAN {iban}. Choisissez le compte de ce relevé.")
    if not compte.iban:
        compte.iban = iban_norm

    imp = ImportReleve(fichier=nom_fichier[:255], iban=iban_norm, compte_id=compte.id, statut="apercu",
                       periode_debut=min(l.date_comptable for l in lignes),
                       periode_fin=max(l.date_comptable for l in lignes), nb_lignes=len(lignes))
    db.session.add(imp)

    deja_importees = set(db.session.scalars(
        select(Paiement.empreinte).where(Paiement.empreinte.in_([l.empreinte for l in lignes]))))
    pris: set[int] = set()
    for i, l in enumerate(lignes):
        etat, paiement_id = "nouveau", None
        if l.empreinte in deja_importees:
            etat = "doublon"
        else:
            cands = candidats(compte.id, l, pris)
            if cands:
                p, ecart = cands[0]
                coherent = (not p.fournisseur) or _noms_proches(p.fournisseur.nom, l.marchand)
                etat = "rapproche" if (ecart <= JOURS_SUR and coherent and len(cands) == 1) else "incertain"
                paiement_id = p.id
                pris.add(p.id)

        categorie_id = fournisseur_id = None
        regle = regle_pour(l.cle_marchand)
        if regle:
            categorie_id, fournisseur_id = regle.categorie_id, regle.fournisseur_id
        elif l.type in CATEGORIE_PAR_TYPE:
            categorie_id = categorie_systeme(CATEGORIE_PAR_TYPE[l.type]).id
        if not fournisseur_id and l.type in ("manuel", "ordre_permanent", "prelevement", "revenu"):
            f = fournisseur_pour(l.marchand)
            fournisseur_id = f.id if f else None

        imp.lignes.append(ImportLigne(
            ordre=i, date=l.date, date_comptable=l.date_comptable, libelle=l.texte_complet,
            montant=l.montant, sens=l.sens, arrondi=l.arrondi, devise_origine=l.devise_origine,
            montant_origine=l.montant_origine, type=l.type, marchand=l.marchand, cle_marchand=l.cle_marchand,
            empreinte=l.empreinte, etat=etat, paiement_id=paiement_id, categorie_id=categorie_id,
            fournisseur_id=fournisseur_id,
        ))
    db.session.commit()
    return imp


# --------------------------------------------------------------------------- enregistrement

def _memoriser(cle: str, categorie_id: int, fournisseur_id: int | None):
    if not cle or not categorie_id:
        return
    regle = db.session.scalar(select(RegleCategorie).where(RegleCategorie.cle_marchand == cle))
    if regle:
        regle.categorie_id = categorie_id
        regle.fournisseur_id = fournisseur_id or regle.fournisseur_id
        regle.updated_at = maintenant()
    else:
        db.session.add(RegleCategorie(cle_marchand=cle, categorie_id=categorie_id, fournisseur_id=fournisseur_id))
        db.session.flush()


def _ajouter_arrondi(imp: ImportReleve, l: ImportLigne):
    if not l.arrondi:
        return 0
    db.session.add(Paiement(
        date=l.date, date_comptable=l.date_comptable, montant=l.arrondi, devise="CHF", montant_chf=l.arrondi,
        compte_id=imp.compte_id, categorie_id=categorie_systeme(CATEGORIE_PAR_TYPE["arrondi"]).id,
        type="arrondi", sens="debit", statut="brouillon", source="import", import_id=imp.id,
        libelle_banque=f"Arrondi en faveur du compte épargne ({l.marchand})", empreinte=l.empreinte + ":arrondi",
    ))
    return 1


def confirmer_import(imp: ImportReleve, decisions: dict[int, dict]) -> tuple[int, int]:
    """decisions[ligne_id] = {"action": "ajouter"|"rapprocher"|"ignorer", "categorie_id": int|None,
    "fournisseur_id": int|None}. Retourne (ajoutées, rapprochées)."""
    if imp.statut != "apercu":
        raise ErreurImport("Cet import est déjà terminé.")
    ajoutees = rapprochees = 0
    for l in imp.lignes:
        if l.etat == "doublon":
            continue
        d = decisions.get(l.id, {})
        defaut = "rapprocher" if l.etat == "rapproche" else "ajouter"
        action = d.get("action") or defaut
        categorie_id = d.get("categorie_id", l.categorie_id)
        fournisseur_id = d.get("fournisseur_id", l.fournisseur_id)
        if action == "ignorer":
            continue
        if action == "rapprocher" and l.paiement_id:
            p = db.session.get(Paiement, l.paiement_id)
            if p and p.empreinte is None:
                p.empreinte = l.empreinte
                p.libelle_banque = l.libelle
                p.date_comptable = l.date_comptable
                p.rapproche = True
                p.import_id = imp.id
                rapprochees += 1
                ajoutees += _ajouter_arrondi(imp, l)
                continue
        db.session.add(Paiement(
            date=l.date, date_comptable=l.date_comptable, montant=l.montant, devise="CHF", montant_chf=l.montant,
            devise_origine=l.devise_origine, montant_origine=l.montant_origine,
            compte_id=imp.compte_id, fournisseur_id=fournisseur_id, categorie_id=categorie_id,
            type=l.type, sens=l.sens, statut="brouillon", source="import", import_id=imp.id,
            libelle_banque=l.libelle, empreinte=l.empreinte,
        ))
        ajoutees += 1 + _ajouter_arrondi(imp, l)
        if d.get("memoriser", True) and categorie_id and l.type not in ("arrondi", "transfert"):
            _memoriser(l.cle_marchand, categorie_id, fournisseur_id)
    imp.statut = "termine"
    imp.nb_ajoutees = ajoutees
    imp.nb_rapprochees = rapprochees
    db.session.commit()
    return ajoutees, rapprochees


def annuler_import(imp: ImportReleve):
    if imp.statut == "apercu":
        imp.statut = "annule"
        db.session.commit()
