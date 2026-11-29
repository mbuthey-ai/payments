"""Modèle de données (voir la spécification)."""
from datetime import datetime

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from . import db

DEVISES = ("CHF", "EUR")
TYPES = {"manuel": "Paiement manuel", "ordre_permanent": "Ordre permanent"}
STATUTS = {"brouillon": "Brouillon", "valide": "Validé"}
SOURCES = {"saisie": "Saisie", "import": "Import"}


def maintenant() -> datetime:
    return datetime.now()


class Horodatage:
    created_at = db.Column(db.DateTime, nullable=False, default=maintenant)
    updated_at = db.Column(db.DateTime, nullable=False, default=maintenant, onupdate=maintenant)


class Compte(Horodatage, db.Model):
    __tablename__ = "compte"
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(120), nullable=False, unique=True)
    banque = db.Column(db.String(120))
    iban = db.Column(db.String(34))
    devise_defaut = db.Column(db.String(3), nullable=False, default="CHF")
    actif = db.Column(db.Boolean, nullable=False, default=True)


class Fournisseur(Horodatage, db.Model):
    __tablename__ = "fournisseur"
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(120), nullable=False, unique=True)
    actif = db.Column(db.Boolean, nullable=False, default=True)


class Categorie(Horodatage, db.Model):
    __tablename__ = "categorie"
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(120), nullable=False, unique=True)
    actif = db.Column(db.Boolean, nullable=False, default=True)


class Description(Horodatage, db.Model):
    __tablename__ = "description"
    __table_args__ = (
        UniqueConstraint("libelle", "fournisseur_id", "categorie_id", name="uq_description_libelle"),
    )
    id = db.Column(db.Integer, primary_key=True)
    libelle = db.Column(db.String(200), nullable=False)
    fournisseur_id = db.Column(db.Integer, db.ForeignKey("fournisseur.id"), nullable=False)
    categorie_id = db.Column(db.Integer, db.ForeignKey("categorie.id"), nullable=False)
    actif = db.Column(db.Boolean, nullable=False, default=True)

    fournisseur = db.relationship("Fournisseur")
    categorie = db.relationship("Categorie")

    @property
    def nom(self) -> str:
        return self.libelle


class OrdrePermanent(Horodatage, db.Model):
    __tablename__ = "ordre_permanent"
    __table_args__ = (
        CheckConstraint("montant > 0", name="ck_ordre_montant_positif"),
        CheckConstraint("jour_du_mois BETWEEN 1 AND 31", name="ck_ordre_jour"),
        CheckConstraint("devise IN ('CHF', 'EUR')", name="ck_ordre_devise"),
    )
    id = db.Column(db.Integer, primary_key=True)
    compte_id = db.Column(db.Integer, db.ForeignKey("compte.id"), nullable=False)
    fournisseur_id = db.Column(db.Integer, db.ForeignKey("fournisseur.id"), nullable=False)
    categorie_id = db.Column(db.Integer, db.ForeignKey("categorie.id"), nullable=False)
    description_id = db.Column(db.Integer, db.ForeignKey("description.id"), nullable=False)
    montant = db.Column(db.Numeric(12, 2), nullable=False)
    devise = db.Column(db.String(3), nullable=False, default="CHF")
    jour_du_mois = db.Column(db.Integer, nullable=False)
    mois_debut = db.Column(db.Date, nullable=False)  # toujours le 1er du mois
    mois_fin = db.Column(db.Date)  # 1er du dernier mois, ou vide = sans fin
    actif = db.Column(db.Boolean, nullable=False, default=True)

    compte = db.relationship("Compte")
    fournisseur = db.relationship("Fournisseur")
    categorie = db.relationship("Categorie")
    description = db.relationship("Description")


class Paiement(Horodatage, db.Model):
    __tablename__ = "paiement"
    __table_args__ = (
        CheckConstraint("montant > 0", name="ck_paiement_montant_positif"),
        CheckConstraint("devise IN ('CHF', 'EUR')", name="ck_paiement_devise"),
        CheckConstraint("type IN ('manuel', 'ordre_permanent')", name="ck_paiement_type"),
        CheckConstraint("statut IN ('brouillon', 'valide')", name="ck_paiement_statut"),
        CheckConstraint("source IN ('saisie', 'import')", name="ck_paiement_source"),
        CheckConstraint(
            "source = 'import' OR fournisseur_id IS NOT NULL", name="ck_paiement_fournisseur_saisie"
        ),
    )
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False, index=True)
    montant = db.Column(db.Numeric(12, 2), nullable=False)
    devise = db.Column(db.String(3), nullable=False, default="CHF")
    montant_chf = db.Column(db.Numeric(12, 2))  # vide seulement pour un ordre EUR pas encore complété
    compte_id = db.Column(db.Integer, db.ForeignKey("compte.id"), nullable=False)
    fournisseur_id = db.Column(db.Integer, db.ForeignKey("fournisseur.id"))
    categorie_id = db.Column(db.Integer, db.ForeignKey("categorie.id"), nullable=False)
    description_id = db.Column(db.Integer, db.ForeignKey("description.id"), nullable=False)
    type = db.Column(db.String(20), nullable=False, default="manuel")
    ordre_permanent_id = db.Column(db.Integer, db.ForeignKey("ordre_permanent.id"))
    statut = db.Column(db.String(20), nullable=False, default="brouillon")
    valide_le = db.Column(db.DateTime)
    modifie = db.Column(db.Boolean, nullable=False, default=False)
    modifie_le = db.Column(db.DateTime)
    supprime = db.Column(db.Boolean, nullable=False, default=False)
    supprime_le = db.Column(db.DateTime)
    source = db.Column(db.String(20), nullable=False, default="saisie")

    compte = db.relationship("Compte")
    fournisseur = db.relationship("Fournisseur")
    categorie = db.relationship("Categorie")
    description = db.relationship("Description")
    ordre_permanent = db.relationship("OrdrePermanent")
    historique = db.relationship(
        "PaiementHistorique",
        back_populates="paiement",
        order_by="PaiementHistorique.date.desc()",
        cascade="all, delete-orphan",
    )

    @property
    def est_valide(self) -> bool:
        return self.statut == "valide"


class PaiementHistorique(db.Model):
    __tablename__ = "paiement_historique"
    __table_args__ = (
        CheckConstraint("action IN ('modification', 'suppression')", name="ck_historique_action"),
    )
    id = db.Column(db.Integer, primary_key=True)
    paiement_id = db.Column(db.Integer, db.ForeignKey("paiement.id"), nullable=False, index=True)
    action = db.Column(db.String(20), nullable=False)
    date = db.Column(db.DateTime, nullable=False, default=maintenant)
    # {"Montant": {"avant": "120.00", "apres": "130.00"}, ...}
    anciennes_valeurs = db.Column(JSONB, nullable=False, default=dict)
    note = db.Column(db.Text, nullable=False)

    paiement = db.relationship("Paiement", back_populates="historique")


# Référentiels gérés depuis l'interface : clé d'URL -> (modèle, libellé singulier, libellé pluriel)
REFERENTIELS = {
    "comptes": (Compte, "compte", "Comptes"),
    "fournisseurs": (Fournisseur, "fournisseur", "Fournisseurs"),
    "categories": (Categorie, "catégorie", "Catégories"),
}
