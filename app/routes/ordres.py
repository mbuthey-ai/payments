"""Définition des ordres permanents."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy import select

from .. import db
from ..models import DEVISES, Categorie, Compte, Description, Fournisseur, OrdrePermanent
from ..services import parse_montant
from .helpers import listes_actives

bp = Blueprint("ordres", __name__, url_prefix="/ordres-permanents")

CHAMPS = ("compte_id", "fournisseur_id", "categorie_id", "description_id", "montant", "devise",
          "jour_du_mois", "mois_debut", "mois_fin", "actif")


def _mois(texte: str | None) -> date | None:
    if not texte:
        return None
    try:
        a, m = (int(x) for x in texte.split("-")[:2])
        return date(a, m, 1)
    except ValueError:
        raise ValueError(texte)


def _lire(form, o: OrdrePermanent) -> dict:
    e = {}

    def entier(nom):
        try:
            return int(form.get(nom) or "")
        except ValueError:
            return None

    o.compte_id = entier("compte_id")
    o.fournisseur_id = entier("fournisseur_id")
    o.categorie_id = entier("categorie_id")
    o.description_id = entier("description_id")
    if not o.compte_id or not db.session.get(Compte, o.compte_id):
        e["compte_id"] = "Choisissez un compte."
    if not o.fournisseur_id or not db.session.get(Fournisseur, o.fournisseur_id):
        e["fournisseur_id"] = "Choisissez un fournisseur."
    if not o.categorie_id or not db.session.get(Categorie, o.categorie_id):
        e["categorie_id"] = "Choisissez une catégorie."
    desc = db.session.get(Description, o.description_id) if o.description_id else None
    if o.description_id and not desc:  # description facultative
        e["description_id"] = "Description inconnue."
    elif desc and (desc.fournisseur_id, desc.categorie_id) != (o.fournisseur_id, o.categorie_id):
        e["description_id"] = "Cette description n'appartient pas à ce fournisseur et cette catégorie."

    try:
        o.montant = parse_montant(form.get("montant"))
        if o.montant is None or o.montant <= 0:
            e["montant"] = "Le montant doit être supérieur à 0."
    except ValueError:
        e["montant"] = "Montant invalide."
    o.devise = form.get("devise") or "CHF"
    if o.devise not in DEVISES:
        e["devise"] = "Devise inconnue."
    o.jour_du_mois = entier("jour_du_mois")
    if not o.jour_du_mois or not 1 <= o.jour_du_mois <= 31:
        e["jour_du_mois"] = "Jour entre 1 et 31."
    try:
        o.mois_debut = _mois(form.get("mois_debut"))
        if not o.mois_debut:
            e["mois_debut"] = "Le mois de début est obligatoire."
    except ValueError:
        e["mois_debut"] = "Mois invalide."
    try:
        o.mois_fin = _mois(form.get("mois_fin"))
    except ValueError:
        e["mois_fin"] = "Mois invalide."
    if o.mois_debut and o.mois_fin and o.mois_fin < o.mois_debut:
        e["mois_fin"] = "Le mois de fin doit suivre le mois de début."
    o.actif = form.get("actif") == "on"
    return e


def _formulaire(o, erreurs=None, nouveau=False):
    listes = listes_actives()
    for cle, attr in (("comptes", "compte"), ("fournisseurs", "fournisseur"), ("categories", "categorie")):
        obj = db.session.get({"compte": Compte, "fournisseur": Fournisseur, "categorie": Categorie}[attr],
                             getattr(o, f"{attr}_id") or 0)
        if obj is not None and obj not in listes[cle]:
            listes[cle].append(obj)
    descriptions = []
    if o.fournisseur_id and o.categorie_id:
        descriptions = db.session.scalars(select(Description).where(
            Description.fournisseur_id == o.fournisseur_id, Description.categorie_id == o.categorie_id,
            (Description.actif.is_(True)) | (Description.id == o.description_id),
        ).order_by(Description.libelle)).all()
    return render_template("ordres/formulaire.html", o=o, erreurs=erreurs or {}, nouveau=nouveau,
                           descriptions=descriptions, devises=DEVISES, **listes)


@bp.route("/")
def liste():
    annee = request.args.get("annee", type=int) or date.today().year
    ordres = db.session.scalars(
        select(OrdrePermanent).order_by(OrdrePermanent.actif.desc(), OrdrePermanent.jour_du_mois)
    ).all()
    return render_template("ordres/liste.html", ordres=ordres, annee=annee)


@bp.route("/nouveau", methods=["GET", "POST"])
def nouveau():
    o = OrdrePermanent(devise="CHF", actif=True, jour_du_mois=1,
                       mois_debut=date(date.today().year, 1, 1))
    if request.method == "POST":
        erreurs = _lire(request.form, o)
        if erreurs:
            return _formulaire(o, erreurs, nouveau=True), 422
        db.session.add(o)
        db.session.commit()
        flash("Ordre permanent ajouté.", "succes")
        return redirect(url_for(".liste"))
    return _formulaire(o, nouveau=True)


@bp.route("/<int:oid>/modifier", methods=["GET", "POST"])
def modifier(oid):
    o = db.session.get(OrdrePermanent, oid)
    if not o:
        abort(404)
    if request.method == "POST":
        saisie = OrdrePermanent()  # copie hors session : rien n'est écrit en cas d'erreur
        erreurs = _lire(request.form, saisie)
        if erreurs:
            saisie.id = o.id
            return _formulaire(saisie, erreurs), 422
        for champ in CHAMPS:
            setattr(o, champ, getattr(saisie, champ))
        db.session.commit()
        flash("Ordre permanent modifié. Les paiements déjà générés gardent leur montant.", "succes")
        return redirect(url_for(".liste"))
    return _formulaire(o)
