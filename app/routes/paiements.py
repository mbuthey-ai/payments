"""Saisie et liste mensuelle des paiements."""
from datetime import date
from decimal import Decimal

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .. import db
from ..filters import mois_fr
from ..models import DEVISES, TYPES, TYPES_PAIEMENTS, Description, Paiement
from ..services import (
    DonneesPaiement, ErreurValidation, creer_paiement, generer_ordres_permanents,
    lire_formulaire_paiement, mois_precedent, mois_suivant, modifier_paiement,
    ordres_actifs_pour, paiements_du_mois, parse_mois, supprimer_paiement, valider_mois,
)
from .helpers import listes_actives

bp = Blueprint("paiements", __name__, url_prefix="/paiements")


def _cle(mois: date) -> str:
    return mois.strftime("%Y-%m")


@bp.route("/")
def liste():
    mois = parse_mois(request.args.get("mois"))
    paiements = paiements_du_mois(mois, TYPES_PAIEMENTS)
    actifs = [p for p in paiements if not p.supprime]
    deja_generes = {p.ordre_permanent_id for p in paiements if p.ordre_permanent_id}
    ordres_a_generer = [o for o in ordres_actifs_pour(mois) if o.id not in deja_generes]
    totaux = {
        "chf": sum((p.montant_chf or Decimal(0) for p in actifs), Decimal(0)),
        "ordres": sum((p.montant_chf or Decimal(0) for p in actifs if p.type == "ordre_permanent"), Decimal(0)),
        "manuels": sum((p.montant_chf or Decimal(0) for p in actifs if p.type == "manuel"), Decimal(0)),
        "eur": sum((p.montant for p in actifs if p.devise == "EUR"), Decimal(0)),
    }
    return render_template(
        "paiements/liste.html",
        mois=mois,
        cle=_cle(mois),
        precedent=_cle(mois_precedent(mois)),
        suivant=_cle(mois_suivant(mois)),
        paiements=paiements,
        totaux=totaux,
        nb_brouillons=sum(1 for p in actifs if p.statut == "brouillon"),
        nb_sans_chf=sum(1 for p in actifs if p.montant_chf is None),
        ordres_a_generer=ordres_a_generer,
    )


def _formulaire(paiement: Paiement | None, donnees: DonneesPaiement, erreurs=None, note=""):
    listes = listes_actives()
    # garder visibles les éléments désactivés déjà utilisés par ce paiement
    if paiement:
        for cle, attr in (("comptes", "compte"), ("fournisseurs", "fournisseur"), ("categories", "categorie")):
            obj = getattr(paiement, attr)
            if obj is not None and obj not in listes[cle]:
                listes[cle].append(obj)
    descriptions = []
    if donnees.fournisseur_id and donnees.categorie_id:
        descriptions = Description.query.filter_by(
            fournisseur_id=donnees.fournisseur_id, categorie_id=donnees.categorie_id
        ).filter((Description.actif.is_(True)) | (Description.id == donnees.description_id)) \
         .order_by(Description.libelle).all()
    return render_template(
        "paiements/formulaire.html",
        paiement=paiement, d=donnees, erreurs=erreurs or {}, note=note,
        descriptions=descriptions, devises=DEVISES, types=TYPES, **listes,
    )


def _donnees_depuis(p: Paiement) -> DonneesPaiement:
    return DonneesPaiement(
        date=p.date, montant=p.montant, devise=p.devise, montant_chf=p.montant_chf,
        compte_id=p.compte_id, fournisseur_id=p.fournisseur_id, categorie_id=p.categorie_id,
        description_id=p.description_id, type=p.type,
    )


@bp.route("/nouveau", methods=["GET", "POST"])
def nouveau():
    if request.method == "POST":
        d = lire_formulaire_paiement(request.form)
        try:
            p = creer_paiement(d)
        except ErreurValidation as e:
            return _formulaire(None, d, e.erreurs), 422
        flash("Paiement enregistré (brouillon).", "succes")
        if request.form.get("continuer"):
            return redirect(url_for(".nouveau", date=p.date.isoformat(), compte_id=p.compte_id))
        return redirect(url_for(".liste", mois=_cle(p.date)))

    mois = parse_mois(request.args.get("mois"))
    jour = date.today() if mois.replace(day=1) == date.today().replace(day=1) else mois
    d = DonneesPaiement(date=jour)
    if request.args.get("date"):
        try:
            d.date = date.fromisoformat(request.args["date"])
        except ValueError:
            pass
    if request.args.get("compte_id", "").isdigit():
        d.compte_id = int(request.args["compte_id"])
    return _formulaire(None, d)


def _retour(p: Paiement) -> str:
    if request.values.get("retour") == "transactions" or p.type not in TYPES_PAIEMENTS:
        return url_for("transactions.liste", mois=_cle(p.date))
    return url_for(".liste", mois=_cle(p.date))


def _paiement_ou_404(pid: int) -> Paiement:
    p = db.session.get(Paiement, pid)
    if not p:
        abort(404)
    return p


@bp.route("/<int:pid>/modifier", methods=["GET", "POST"])
def modifier(pid):
    p = _paiement_ou_404(pid)
    if p.source == "import":
        return redirect(url_for("transactions.classer", pid=p.id))
    if p.supprime:
        flash("Un paiement supprimé ne peut plus être modifié.", "erreur")
        return redirect(url_for(".historique", pid=p.id))
    if request.method == "POST":
        d = lire_formulaire_paiement(request.form)
        note = request.form.get("note", "")
        try:
            modifier_paiement(p, d, note)
        except ErreurValidation as e:
            db.session.rollback()
            return _formulaire(p, d, e.erreurs, note), 422
        flash("Paiement modifié.", "succes")
        return redirect(url_for(".liste", mois=_cle(p.date)))
    return _formulaire(p, _donnees_depuis(p))


@bp.route("/<int:pid>/supprimer", methods=["GET", "POST"])
def supprimer(pid):
    p = _paiement_ou_404(pid)
    cle = _cle(p.date)
    if request.method == "POST":
        try:
            efface = supprimer_paiement(p, request.form.get("note"))
        except ErreurValidation as e:
            return render_template("paiements/supprimer.html", p=p, erreurs=e.erreurs,
                                   note=request.form.get("note", "")), 422
        flash("Brouillon supprimé." if efface else
              "Marqué comme supprimé. Il n'est plus compté dans les totaux.", "succes")
        return redirect(_retour(p) if not efface else url_for(".liste", mois=cle))
    return render_template("paiements/supprimer.html", p=p, erreurs={}, note="")


@bp.route("/<int:pid>/historique")
def historique(pid):
    return render_template("paiements/historique.html", p=_paiement_ou_404(pid))


@bp.route("/generer-ordres", methods=["POST"])
def generer_ordres():
    mois = parse_mois(request.form.get("mois"))
    crees, ignores = generer_ordres_permanents(mois)
    if crees:
        flash(f"{crees} ordre(s) permanent(s) ajouté(s) pour {mois_fr(mois)}.", "succes")
    else:
        flash(f"Aucun nouvel ordre permanent à ajouter pour {mois_fr(mois)}.", "info")
    return redirect(url_for(".liste", mois=_cle(mois)))


@bp.route("/valider-mois", methods=["POST"])
def valider():
    mois = parse_mois(request.form.get("mois"))
    try:
        n = valider_mois(mois, TYPES_PAIEMENTS)
    except ErreurValidation as e:
        flash(e.erreurs["montant_chf"], "erreur")
        return redirect(url_for(".liste", mois=_cle(mois)))
    flash(f"{n} paiement(s) validé(s) pour {mois_fr(mois)}." if n else "Aucun brouillon à valider.",
          "succes" if n else "info")
    return redirect(url_for(".liste", mois=_cle(mois)))
