import os

import pytest

from app import create_app, db
from app.models import Categorie, Compte, Description, Fournisseur

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://localhost:5432/paiements_test")


@pytest.fixture()
def app():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": TEST_DB, "SECRET_KEY": "test"})
    with app.app_context():
        db.drop_all()
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def ref(app):
    """Un jeu minimal de listes."""
    compte = Compte(nom="Raiffeisen privé")
    swisscom = Fournisseur(nom="Swisscom")
    regie = Fournisseur(nom="Régie Dupont")
    telecom = Categorie(nom="Télécom")
    logement = Categorie(nom="Logement")
    db.session.add_all([compte, swisscom, regie, telecom, logement])
    db.session.flush()
    abo = Description(libelle="Abonnement mobile", fournisseur_id=swisscom.id, categorie_id=telecom.id)
    loyer = Description(libelle="Loyer", fournisseur_id=regie.id, categorie_id=logement.id)
    db.session.add_all([abo, loyer])
    db.session.commit()
    return {"compte": compte, "swisscom": swisscom, "regie": regie, "telecom": telecom,
            "logement": logement, "abo": abo, "loyer": loyer}
