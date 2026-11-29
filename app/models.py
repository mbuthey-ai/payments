"""Modèle de données (voir la spécification)."""
from datetime import datetime

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from . import db

DEVISES = ("CHF", "EUR")
TYPES = {
    "manuel": "Paiement manuel",
    "ordre_permanent": "Ordre permanent",
    "carte": "Carte",
    "twint": "Twint",
    "prelevement": "Prélèvement (LSV)",
    "retrait": "Retrait d'espèces",
    "transfert": "Transfert",
    "arrondi": "Arrondi épargne",
    "revenu": "Revenu",
    "remboursement": "Remboursement",
    "frais": "Frais bancaires",
    "autre": "Autre",
}
# Types saisis par l'utilisateur : la page « Paiements » ne montre que ceux-ci.
TYPES_PAIEMENTS = ("manuel", "ordre_permanent")
# Familles pour les filtres de la page Transactions et des rapports
FAMILLES = {
    "paiements": ("Paiements et ordres permanents", ("manuel", "ordre_permanent")),
    "carte_twint": ("Carte et Twint", ("carte", "twint")),
    "autres": ("Autres (prélèvements, retraits, frais…)", ("prelevement", "retrait", "frais", "autre")),
    "revenus": ("Revenus et remboursements", ("revenu", "remboursement")),
    "transferts": ("Transferts et arrondis", ("transfert", "arrondi")),
}
# Ne comptent pas comme dépenses : argent déplacé vers un autre compte à soi
TYPES_TRANSFERT = ("transfert", "arrondi")
SENS = {"debit": "Débit", "credit": "Crédit"}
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
    description_id = db.Column(db.Integer, db.ForeignKey("description.id"))  # facultative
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
        CheckConstraint(
            "type IN ('manuel', 'ordre_permanent', 'carte', 'twint', 'prelevement', 'retrait', "
            "'transfert', 'arrondi', 'revenu', 'remboursement', 'frais', 'autre')",
            name="ck_paiement_type"),
        CheckConstraint("sens IN ('debit', 'credit')", name="ck_paiement_sens"),
        CheckConstraint("source = 'import' OR categorie_id IS NOT NULL", name="ck_paiement_categorie_saisie"),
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
    categorie_id = db.Column(db.Integer, db.ForeignKey("categorie.id"))  # vide = « à classer » (import)
    description_id = db.Column(db.Integer, db.ForeignKey("description.id"))  # facultative
    type = db.Column(db.String(20), nullable=False, default="manuel")
    ordre_permanent_id = db.Column(db.Integer, db.ForeignKey("ordre_permanent.id"))
    statut = db.Column(db.String(20), nullable=False, default="brouillon")
    valide_le = db.Column(db.DateTime)
    modifie = db.Column(db.Boolean, nullable=False, default=False)
    modifie_le = db.Column(db.DateTime)
    supprime = db.Column(db.Boolean, nullable=False, default=False)
    supprime_le = db.Column(db.DateTime)
    source = db.Column(db.String(20), nullable=False, default="saisie")
    sens = db.Column(db.String(6), nullable=False, default="debit")
    # Données du relevé bancaire (lignes importées ou paiements saisis rapprochés)
    libelle_banque = db.Column(db.Text)
    date_comptable = db.Column(db.Date)
    devise_origine = db.Column(db.String(3))      # ex. EUR pour un achat par carte à l'étranger
    montant_origine = db.Column(db.Numeric(12, 2))
    import_id = db.Column(db.Integer, db.ForeignKey("import_releve.id"))
    empreinte = db.Column(db.String(80), unique=True)  # identifie la ligne du relevé (évite les doublons)
    rapproche = db.Column(db.Boolean, nullable=False, default=False)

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

    @property
    def montant_signe(self):
        """Montant CHF avec signe : négatif pour un débit."""
        if self.montant_chf is None:
            return None
        return self.montant_chf if self.sens == "credit" else -self.montant_chf

    @property
    def libelle(self) -> str:
        """Texte court pour les listes."""
        morceaux = [x for x in (self.fournisseur.nom if self.fournisseur else None,
                                self.description.libelle if self.description else None) if x]
        if morceaux:
            return " · ".join(morceaux)
        if self.libelle_banque:
            if self.type == "arrondi":
                return self.libelle_banque
            from .importation import classer
            premiere = self.libelle_banque.split("\n")[0]
            return classer(premiere, self.sens)[1] or premiere
        return ""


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


class ImportReleve(db.Model):
    """Un fichier de relevé importé."""
    __tablename__ = "import_releve"
    __table_args__ = (
        CheckConstraint("statut IN ('apercu', 'termine', 'annule')", name="ck_import_statut"),
    )
    id = db.Column(db.Integer, primary_key=True)
    fichier = db.Column(db.String(255), nullable=False)
    banque = db.Column(db.String(50), nullable=False, default="Raiffeisen")
    iban = db.Column(db.String(34))
    compte_id = db.Column(db.Integer, db.ForeignKey("compte.id"), nullable=False)
    date_import = db.Column(db.DateTime, nullable=False, default=maintenant)
    periode_debut = db.Column(db.Date)
    periode_fin = db.Column(db.Date)
    statut = db.Column(db.String(20), nullable=False, default="apercu")
    nb_lignes = db.Column(db.Integer, nullable=False, default=0)
    nb_ajoutees = db.Column(db.Integer, nullable=False, default=0)
    nb_rapprochees = db.Column(db.Integer, nullable=False, default=0)

    compte = db.relationship("Compte")
    lignes = db.relationship("ImportLigne", back_populates="import_releve", order_by="ImportLigne.ordre",
                             cascade="all, delete-orphan")


class ImportLigne(db.Model):
    """Une ligne du relevé, gardée le temps de l'aperçu."""
    __tablename__ = "import_ligne"
    id = db.Column(db.Integer, primary_key=True)
    import_id = db.Column(db.Integer, db.ForeignKey("import_releve.id"), nullable=False, index=True)
    ordre = db.Column(db.Integer, nullable=False)
    date = db.Column(db.Date, nullable=False)
    date_comptable = db.Column(db.Date, nullable=False)
    libelle = db.Column(db.Text, nullable=False)
    montant = db.Column(db.Numeric(12, 2), nullable=False)   # CHF, positif, arrondi déduit
    sens = db.Column(db.String(6), nullable=False)
    arrondi = db.Column(db.Numeric(12, 2))                   # part versée au compte épargne
    devise_origine = db.Column(db.String(3))
    montant_origine = db.Column(db.Numeric(12, 2))
    type = db.Column(db.String(20), nullable=False)
    marchand = db.Column(db.String(200))
    cle_marchand = db.Column(db.String(200))
    empreinte = db.Column(db.String(80), nullable=False)
    # nouveau | rapproche | incertain | doublon
    etat = db.Column(db.String(20), nullable=False)
    paiement_id = db.Column(db.Integer, db.ForeignKey("paiement.id"))   # paiement saisi correspondant
    categorie_id = db.Column(db.Integer, db.ForeignKey("categorie.id"))  # suggestion
    fournisseur_id = db.Column(db.Integer, db.ForeignKey("fournisseur.id"))

    import_releve = db.relationship("ImportReleve", back_populates="lignes")
    paiement = db.relationship("Paiement")
    categorie = db.relationship("Categorie")
    fournisseur = db.relationship("Fournisseur")


class RegleCategorie(Horodatage, db.Model):
    """Catégorie (et fournisseur) retenus pour un marchand, appris lors des imports."""
    __tablename__ = "regle_categorie"
    id = db.Column(db.Integer, primary_key=True)
    cle_marchand = db.Column(db.String(200), nullable=False, unique=True)
    categorie_id = db.Column(db.Integer, db.ForeignKey("categorie.id"), nullable=False)
    fournisseur_id = db.Column(db.Integer, db.ForeignKey("fournisseur.id"))

    categorie = db.relationship("Categorie")
    fournisseur = db.relationship("Fournisseur")


# Référentiels gérés depuis l'interface : clé d'URL -> (modèle, libellé singulier, libellé pluriel)
REFERENTIELS = {
    "comptes": (Compte, "compte", "Comptes"),
    "fournisseurs": (Fournisseur, "fournisseur", "Fournisseurs"),
    "categories": (Categorie, "catégorie", "Catégories"),
}
