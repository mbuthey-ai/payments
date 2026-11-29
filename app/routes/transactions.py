"""Vue « Toutes les transactions » et classement des lignes importées."""
from decimal import Decimal

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy import select

from .. import db
from ..filters import mois_fr
from ..models import FAMILLES, TYPES_TRANSFERT, Categorie, Compte, Description, Paiement
from ..services import (
    ErreurValidation, classer_transaction, mois_precedent, mois_suivant, paiements_du_mois, parse_mois,
    valider_mois,
)
from .helpers import listes_actives, toutes_listes

bp = Blueprint("transactions", __name__, url_prefix="/transactions")


def _cle(mois):
    return mois.strftime("%Y-%m")


@bp.route("/")
def liste():
    mois = parse_mois(request.args.get("mois"))
    famille = request.args.get("famille", "")
    compte_id = request.args.get("compte_id", type=int)
    categorie = request.args.get("categorie", "")
    recherche = (request.args.get("q") or "").strip().lower()

    tous = paiements_du_mois(mois)
    lignes = tous
    if famille in FAMILLES:
        lignes = [p for p in lignes if p.type in FAMILLES[famille][1]]
    if compte_id:
        lignes = [p for p in lignes if p.compte_id == compte_id]
    if categorie == "a_classer":
        lignes = [p for p in lignes if p.categorie_id is None and not p.supprime]
    elif categorie.isdigit():
        lignes = [p for p in lignes if p.categorie_id == int(categorie)]
    if recherche:
        lignes = [p for p in lignes if recherche in " ".join(filter(None, [
            p.libelle_banque, p.fournisseur.nom if p.fournisseur else None,
            p.description.libelle if p.description else None, p.categorie.nom if p.categorie else None,
        ])).lower()]

    actifs = [p for p in lignes if not p.supprime]
    zero = Decimal(0)
    totaux = {
        "depenses": sum((p.montant_chf or zero for p in actifs
                         if p.sens == "debit" and p.type not in TYPES_TRANSFERT), zero),
        "revenus": sum((p.montant_chf or zero for p in actifs if p.sens == "credit"), zero),
        "transferts": sum((p.montant_chf or zero for p in actifs
                           if p.sens == "debit" and p.type in TYPES_TRANSFERT), zero),
        "carte_twint": sum((p.montant_chf or zero for p in actifs
                            if p.sens == "debit" and p.type in ("carte", "twint")), zero),
    }
    totaux["solde"] = totaux["revenus"] - totaux["depenses"] - totaux["transferts"]
    nb_a_classer = sum(1 for p in tous if p.categorie_id is None and not p.supprime)
    return render_template(
        "transactions/liste.html", mois=mois, cle=_cle(mois), precedent=_cle(mois_precedent(mois)),
        suivant=_cle(mois_suivant(mois)), lignes=lignes, totaux=totaux, familles=FAMILLES,
        famille=famille, compte_id=compte_id, categorie=categorie, q=request.args.get("q", ""),
        nb_a_classer=nb_a_classer, nb_brouillons=sum(1 for p in tous if p.statut == "brouillon" and not p.supprime),
        nb_total=len(tous), **toutes_listes(),
    )


@bp.route("/valider-mois", methods=["POST"])
def valider():
    mois = parse_mois(request.form.get("mois"))
    try:
        n = valider_mois(mois)
    except ErreurValidation as e:
        flash(e.erreurs["montant_chf"], "erreur")
        return redirect(url_for(".liste", mois=_cle(mois)))
    flash(f"{n} transaction(s) validée(s) pour {mois_fr(mois)}." if n else "Aucun brouillon à valider.",
          "succes" if n else "info")
    return redirect(url_for(".liste", mois=_cle(mois)))


@bp.route("/<int:pid>/classer", methods=["GET", "POST"])
def classer(pid):
    p = db.session.get(Paiement, pid)
    if not p:
        abort(404)
    if p.source == "saisie" and request.method == "GET":
        return redirect(url_for("paiements.modifier", pid=p.id))
    erreurs, note = {}, ""
    valeurs = {"categorie_id": p.categorie_id, "fournisseur_id": p.fournisseur_id,
               "description_id": p.description_id}
    if request.method == "POST":
        valeurs = {k: request.form.get(k, type=int) for k in valeurs}
        note = request.form.get("note", "")
        try:
            classer_transaction(p, valeurs["categorie_id"], valeurs["fournisseur_id"], valeurs["description_id"],
                                note, memoriser=request.form.get("memoriser") == "on")
        except ErreurValidation as e:
            db.session.rollback()
            erreurs = e.erreurs
        else:
            flash("Transaction classée.", "succes")
            return redirect(request.form.get("suivant") or url_for(".liste", mois=_cle(p.date)))

    listes = listes_actives()
    for cle, modele, val in (("categories", Categorie, valeurs["categorie_id"]),):
        obj = db.session.get(modele, val) if val else None
        if obj is not None and obj not in listes[cle]:
            listes[cle].append(obj)
    descriptions = []
    if valeurs["fournisseur_id"] and valeurs["categorie_id"]:
        descriptions = db.session.scalars(select(Description).where(
            Description.fournisseur_id == valeurs["fournisseur_id"],
            Description.categorie_id == valeurs["categorie_id"]).order_by(Description.libelle)).all()
    # prochaine transaction à classer du même mois (pour enchaîner)
    suivante = next((x for x in paiements_du_mois(p.date.replace(day=1))
                     if x.categorie_id is None and not x.supprime and x.id != p.id), None)
    return render_template("transactions/classer.html", p=p, v=valeurs, erreurs=erreurs, note=note,
                           descriptions=descriptions, suivante=suivante, **listes), (422 if erreurs else 200)
