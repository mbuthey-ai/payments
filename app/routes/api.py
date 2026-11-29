"""Petits points d'accès JSON utilisés par le formulaire (listes dépendantes, ajout rapide)."""
from flask import Blueprint, jsonify, request
from sqlalchemy import func, select

from .. import db
from ..models import REFERENTIELS, Categorie, Description, Fournisseur

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.get("/descriptions")
def descriptions():
    try:
        fid = int(request.args.get("fournisseur_id", ""))
        cid = int(request.args.get("categorie_id", ""))
    except ValueError:
        return jsonify([])
    rows = db.session.scalars(
        select(Description)
        .where(Description.fournisseur_id == fid, Description.categorie_id == cid,
               Description.actif.is_(True))
        .order_by(Description.libelle)
    ).all()
    return jsonify([{"id": d.id, "nom": d.libelle} for d in rows])


@bp.post("/<cle>")
def ajouter(cle):
    """Ajout rapide depuis le formulaire. Réutilise l'élément s'il existe déjà (même nom)."""
    data = request.get_json(silent=True) or {}
    nom = (data.get("nom") or "").strip()
    if not nom:
        return jsonify({"erreur": "Le nom est obligatoire."}), 400

    if cle == "descriptions":
        try:
            fid, cid = int(data.get("fournisseur_id")), int(data.get("categorie_id"))
        except (TypeError, ValueError):
            return jsonify({"erreur": "Choisissez d'abord un fournisseur et une catégorie."}), 400
        if not db.session.get(Fournisseur, fid) or not db.session.get(Categorie, cid):
            return jsonify({"erreur": "Fournisseur ou catégorie inconnu."}), 400
        existant = db.session.scalar(select(Description).where(
            func.lower(Description.libelle) == nom.lower(),
            Description.fournisseur_id == fid, Description.categorie_id == cid))
        if existant:
            existant.actif = True
            db.session.commit()
            return jsonify({"id": existant.id, "nom": existant.libelle})
        obj = Description(libelle=nom, fournisseur_id=fid, categorie_id=cid)
        db.session.add(obj)
        db.session.commit()
        return jsonify({"id": obj.id, "nom": obj.libelle}), 201

    if cle not in REFERENTIELS:
        return jsonify({"erreur": "Liste inconnue."}), 404
    modele = REFERENTIELS[cle][0]
    existant = db.session.scalar(select(modele).where(func.lower(modele.nom) == nom.lower()))
    if existant:
        existant.actif = True
        db.session.commit()
        return jsonify({"id": existant.id, "nom": existant.nom})
    obj = modele(nom=nom)
    db.session.add(obj)
    db.session.commit()
    return jsonify({"id": obj.id, "nom": obj.nom}), 201
