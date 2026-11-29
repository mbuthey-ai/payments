"""Import des relevés bancaires : envoi du fichier, aperçu, confirmation."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy import select

from .. import db
from ..importation import ErreurImport, annuler_import, confirmer_import, preparer_import
from ..models import Compte, ImportReleve
from .helpers import listes_actives

bp = Blueprint("imports", __name__, url_prefix="/imports")


@bp.route("/", methods=["GET", "POST"])
def index():
    erreur = None
    compte_id = request.form.get("compte_id", type=int)
    if request.method == "POST":
        fichier = request.files.get("fichier")
        if not fichier or not fichier.filename:
            erreur = "Choisissez le fichier CSV téléchargé depuis votre e-banking."
        else:
            try:
                imp = preparer_import(fichier.filename, fichier.read(), compte_id)
            except ErreurImport as e:
                db.session.rollback()
                erreur = str(e)
            else:
                return redirect(url_for(".apercu", iid=imp.id))
    imports = db.session.scalars(select(ImportReleve).order_by(ImportReleve.date_import.desc()).limit(30)).all()
    comptes = db.session.scalars(select(Compte).where(Compte.actif.is_(True)).order_by(Compte.nom)).all()
    return render_template("imports/index.html", imports=imports, comptes=comptes, erreur=erreur,
                           compte_id=compte_id), (422 if erreur else 200)


def _import_ou_404(iid) -> ImportReleve:
    imp = db.session.get(ImportReleve, iid)
    if not imp:
        abort(404)
    return imp


@bp.route("/<int:iid>")
def apercu(iid):
    imp = _import_ou_404(iid)
    compte = {e: sum(1 for l in imp.lignes if l.etat == e) for e in ("nouveau", "rapproche", "incertain", "doublon")}
    return render_template("imports/apercu.html", imp=imp, compte=compte, **listes_actives())


@bp.route("/<int:iid>/confirmer", methods=["POST"])
def confirmer(iid):
    imp = _import_ou_404(iid)
    decisions = {}
    for l in imp.lignes:
        decisions[l.id] = {
            "action": request.form.get(f"action_{l.id}") or None,
            "categorie_id": request.form.get(f"categorie_{l.id}", type=int),
            "fournisseur_id": request.form.get(f"fournisseur_{l.id}", type=int),
            "memoriser": request.form.get("memoriser") == "on",
        }
    try:
        ajoutees, rapprochees = confirmer_import(imp, decisions)
    except ErreurImport as e:
        flash(str(e), "erreur")
        return redirect(url_for(".apercu", iid=iid))
    flash(f"Import terminé : {ajoutees} transaction(s) ajoutée(s), {rapprochees} paiement(s) rapproché(s).",
          "succes")
    return redirect(url_for("transactions.liste", mois=imp.periode_debut.strftime("%Y-%m")))


@bp.route("/<int:iid>/annuler", methods=["POST"])
def annuler(iid):
    annuler_import(_import_ou_404(iid))
    flash("Import annulé : rien n'a été enregistré.", "info")
    return redirect(url_for(".index"))
