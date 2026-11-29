"""Utilitaires partagés par les vues."""
from sqlalchemy import select

from .. import db
from ..models import Categorie, Compte, Fournisseur


def listes_actives():
    """Listes déroulantes du formulaire (éléments actifs, triés par nom)."""
    def actifs(modele):
        return db.session.scalars(
            select(modele).where(modele.actif.is_(True)).order_by(modele.nom)
        ).all()
    return {
        "comptes": actifs(Compte),
        "fournisseurs": actifs(Fournisseur),
        "categories": actifs(Categorie),
    }


def toutes_listes():
    """Pour les filtres de rapports (inactifs inclus)."""
    def tous(modele):
        return db.session.scalars(select(modele).order_by(modele.nom)).all()
    return {
        "comptes": tous(Compte),
        "fournisseurs": tous(Fournisseur),
        "categories": tous(Categorie),
    }
