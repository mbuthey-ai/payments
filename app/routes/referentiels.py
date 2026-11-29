"""Gestion des listes : comptes, fournisseurs, catégories, descriptions."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from .. import db
from ..models import DEVISES, REFERENTIELS, Categorie, Description, Fournisseur

bp = Blueprint("referentiels", __name__, url_prefix="/listes")


@bp.route("/descriptions", methods=["GET", "POST"])
def descriptions():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "ajouter":
            libelle = (request.form.get("libelle") or "").strip()
            fid = request.form.get("fournisseur_id", type=int)
            cid = request.form.get("categorie_id", type=int)
            if not libelle or not fid or not cid:
                flash("Libellé, fournisseur et catégorie sont obligatoires.", "erreur")
            else:
                db.session.add(Description(libelle=libelle, fournisseur_id=fid, categorie_id=cid))
                try:
                    db.session.commit()
                    flash("Description ajoutée.", "succes")
                except IntegrityError:
                    db.session.rollback()
                    flash("Cette description existe déjà pour ce fournisseur et cette catégorie.", "erreur")
        else:
            _maj_element(Description, "libelle")
        return redirect(url_for(".descriptions", **request.args))

    q = select(Description).join(Fournisseur).join(Categorie)
    fid = request.args.get("fournisseur_id", type=int)
    cid = request.args.get("categorie_id", type=int)
    if fid:
        q = q.where(Description.fournisseur_id == fid)
    if cid:
        q = q.where(Description.categorie_id == cid)
    elements = db.session.scalars(
        q.order_by(Description.actif.desc(), Fournisseur.nom, Categorie.nom, Description.libelle)
    ).all()
    return render_template(
        "referentiels/descriptions.html", elements=elements, fid=fid, cid=cid,
        fournisseurs=db.session.scalars(select(Fournisseur).order_by(Fournisseur.nom)).all(),
        categories=db.session.scalars(select(Categorie).order_by(Categorie.nom)).all(),
    )


def _maj_element(modele, champ_nom: str):
    obj = db.session.get(modele, request.form.get("id", type=int) or 0)
    if not obj:
        abort(404)
    action = request.form.get("action")
    if action == "basculer":
        obj.actif = not obj.actif
        db.session.commit()
        flash("Élément réactivé." if obj.actif else
              "Élément désactivé : il n'apparaît plus dans les listes de saisie.", "succes")
        return
    if action == "renommer":
        nom = (request.form.get("nom") or "").strip()
        if not nom:
            flash("Le nom ne peut pas être vide.", "erreur")
            return
        setattr(obj, champ_nom, nom)
        if modele.__tablename__ == "compte":
            obj.banque = (request.form.get("banque") or "").strip() or None
            obj.iban = (request.form.get("iban") or "").replace(" ", "").upper() or None
            if request.form.get("devise_defaut") in DEVISES:
                obj.devise_defaut = request.form["devise_defaut"]
        try:
            db.session.commit()
            flash("Modifications enregistrées.", "succes")
        except IntegrityError:
            db.session.rollback()
            flash("Ce nom existe déjà.", "erreur")


@bp.route("/<cle>", methods=["GET", "POST"])
def liste(cle):
    if cle not in REFERENTIELS:
        abort(404)
    modele, singulier, pluriel = REFERENTIELS[cle]
    if request.method == "POST":
        if request.form.get("action") == "ajouter":
            nom = (request.form.get("nom") or "").strip()
            if not nom:
                flash("Le nom est obligatoire.", "erreur")
            elif db.session.scalar(select(modele).where(func.lower(modele.nom) == nom.lower())):
                flash(f"Ce {singulier} existe déjà." if singulier != "catégorie"
                      else "Cette catégorie existe déjà.", "erreur")
            else:
                obj = modele(nom=nom)
                if cle == "comptes":
                    obj.banque = (request.form.get("banque") or "").strip() or None
                    obj.iban = (request.form.get("iban") or "").replace(" ", "").upper() or None
                    obj.devise_defaut = request.form.get("devise_defaut") if request.form.get(
                        "devise_defaut") in DEVISES else "CHF"
                db.session.add(obj)
                db.session.commit()
                flash("Ajouté.", "succes")
        else:
            _maj_element(modele, "nom")
        return redirect(url_for(".liste", cle=cle))
    elements = db.session.scalars(select(modele).order_by(modele.actif.desc(), modele.nom)).all()
    return render_template("referentiels/liste.html", cle=cle, singulier=singulier, pluriel=pluriel,
                           elements=elements, devises=DEVISES)
