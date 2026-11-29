"""Import des relevés CSV Raiffeisen (fichier d'exemple fictif, même format que l'export e-banking)."""
import html
from datetime import date
from decimal import Decimal

import pytest

from app import db
from app.importation import ErreurImport, confirmer_import, lire_csv, preparer_import
from app.models import ImportReleve, OrdrePermanent, Paiement, RegleCategorie
from app.rapports import Filtres, synthese
from app.services import generer_ordres_permanents

IBAN = "CH0000000000000000001"

LIGNES = [
    "IBAN;Booked At;Text;Credit/Debit Amount;Balance;Valuta Date",
    f"{IBAN};2026-10-01 00:00:00.0;Achat TWINT BILLETTERIE SA;-50;1000;2026-10-01 00:00:00.0",
    ";;y compris le montant de l'arrondi de CHF 0.30 en faveur de Compte épargne CH00 CHF 49.70;;;",
    f"{IBAN};2026-10-02 00:00:00.0;Achat Denner Satellit 5095 01.10.2026, 18:25, No carte Debit Mastercard 5574xxxx;-16;984;2026-10-02 00:00:00.0",
    ";;y compris le montant de l'arrondi de CHF 0.70 en faveur de Compte épargne CH00;;;",
    f"{IBAN};2026-10-03 00:00:00.0;Achat GOLF CLUB 01.10.2026, 09:03, No carte Debit Mastercard 5574xxxx EUR 3.50, taux de change 0.9491;-5;979;2026-10-03 00:00:00.0",
    ";;y compris le montant de l'arrondi de CHF 0.18 en faveur de Compte épargne CH00;;;",
    f"{IBAN};2026-10-03 00:00:00.0;Achat GOLF CLUB 01.10.2026, 09:03, No carte Debit Mastercard 5574xxxx EUR 3.50, taux de change 0.9491;-5;974;2026-10-03 00:00:00.0",
    ";;y compris le montant de l'arrondi de CHF 0.18 en faveur de Compte épargne CH00;;;",
    f"{IBAN};2026-10-05 00:00:00.0;Paiement TWINT DUPONT, JEAN;-200;774;2026-10-05 00:00:00.0",
    ";; CHF 200.00;;;",
    f"{IBAN};2026-10-12 00:00:00.0;Retrait au Bancomat BCV AVENCHES 10.10.2026, 11:32, No carte Debit Mastercard 5574xxxx;-100;674;2026-10-12 00:00:00.0",
    f"{IBAN};2026-10-23 00:00:00.0;Crédit EMPLOYEUR SA;5000;5674;2026-10-23 00:00:00.0",
    ";;Payé pour: EMPLOYEUR SA SALAIRE / CHF 5'000.00;;;",
    f"{IBAN};2026-10-26 00:00:00.0;Remboursement achat, 23.10.2026, 12:11 Manor AG, No carte Debit Mastercard 5574xxxx;29.95;5703.95;2026-10-26 00:00:00.0",
    f"{IBAN};2026-10-29 00:00:00.0;Prix du paquet Raiffeisen MemberPlus 01.10.2026 - 31.10.2026;-4;5699.95;2026-10-29 00:00:00.0",
    f"{IBAN};2026-10-30 00:00:00.0;Transfert sur Compte immobilier CH00 0000;-1500;4199.95;2026-10-30 00:00:00.0",
    f"{IBAN};2026-10-30 00:00:00.0;Paiement Sunrise Sàrl;-80.7;4119.25;2026-10-30 00:00:00.0",
    ";;8152 Glattpark CHF 80.70;;;",
    f"{IBAN};2026-10-30 00:00:00.0;Ordre permanent Régie Dupont;-1800;2319.25;2026-10-30 00:00:00.0",
    f"{IBAN};2026-10-30 00:00:00.0;Paiement Salt Mobile SA;-68.4;2250.85;2026-10-30 00:00:00.0",
    f"{IBAN};2026-10-14 00:00:00.0;SEPA LSV FULLI - mobilis EUR 112.90, taux de change 0.9489 Tollbadge/REF: 1;-109.13;2141.72;2026-10-14 00:00:00.0",
]


def fichier(lignes=LIGNES) -> bytes:
    return ("\r\n".join(lignes) + "\r\n").encode("cp1252")


def test_lecture_et_classement():
    ls = lire_csv(fichier())
    types = [l.type for l in ls]
    assert types == ["twint", "carte", "carte", "carte", "twint", "retrait", "revenu", "remboursement",
                     "frais", "transfert", "manuel", "ordre_permanent", "manuel", "prelevement"]
    twint = ls[0]
    assert twint.montant == Decimal("49.70") and twint.arrondi == Decimal("0.30") and twint.marchand == "BILLETTERIE SA"
    denner = ls[1]
    assert denner.marchand == "Denner Satellit 5095" and denner.cle_marchand == "DENNER SATELLIT"
    assert denner.date == date(2026, 10, 2)  # date de comptabilisation
    golf = ls[2]
    assert golf.devise_origine == "EUR" and golf.montant_origine == Decimal("3.50")
    assert ls[2].empreinte != ls[3].empreinte  # deux achats identiques restent deux lignes
    assert ls[6].sens == "credit" and ls[6].montant == Decimal("5000")
    assert ls[7].marchand == "Manor AG"
    assert ls[13].marchand == "FULLI - mobilis" and ls[13].devise_origine == "EUR"


def test_fichier_non_raiffeisen():
    with pytest.raises(ErreurImport):
        lire_csv(b"Date;Montant\n2026-10-01;12\n")


def test_compte_obligatoire(app, ref):
    with pytest.raises(ErreurImport, match="IBAN"):
        preparer_import("releve.csv", fichier(), None)
    imp = preparer_import("releve.csv", fichier(), ref["compte"].id)
    assert ref["compte"].iban == IBAN  # IBAN mémorisé : la prochaine fois le compte est trouvé seul
    assert imp.nb_lignes == 14


def _saisie(ref, jour, montant, fournisseur, categorie, statut="valide"):
    p = Paiement(date=jour, montant=Decimal(montant), devise="CHF", montant_chf=Decimal(montant),
                 compte_id=ref["compte"].id, fournisseur_id=fournisseur.id, categorie_id=categorie.id,
                 type="manuel", statut=statut, source="saisie")
    db.session.add(p)
    db.session.commit()
    return p


def test_rapprochement_et_enregistrement(app, ref):
    from app.models import Fournisseur
    sunrise = Fournisseur(nom="Sunrise")
    salt = Fournisseur(nom="Salt Mobile")
    db.session.add_all([sunrise, salt])
    db.session.commit()
    p_sunrise = _saisie(ref, date(2026, 10, 28), "80.70", sunrise, ref["telecom"])        # 2 jours -> rapproché
    p_salt = _saisie(ref, date(2026, 10, 20), "68.40", salt, ref["telecom"])              # 10 jours -> à confirmer
    db.session.add(OrdrePermanent(compte_id=ref["compte"].id, fournisseur_id=ref["regie"].id,
                                  categorie_id=ref["logement"].id, montant=Decimal("1800"), devise="CHF",
                                  jour_du_mois=31, mois_debut=date(2026, 1, 1), actif=True))
    db.session.commit()
    generer_ordres_permanents(date(2026, 10, 1))  # ordre généré le 31.10 (brouillon)
    p_ordre = db.session.query(Paiement).filter_by(type="ordre_permanent").one()

    ref["compte"].iban = IBAN
    db.session.commit()
    imp = preparer_import("releve.csv", fichier(), None)
    etats = {l.marchand: l.etat for l in imp.lignes}
    assert etats["Sunrise Sàrl"] == "rapproche"
    assert etats["Régie Dupont"] == "rapproche"
    assert etats["Salt Mobile SA"] == "incertain"
    assert etats["BILLETTERIE SA"] == "nouveau"
    # catégories système proposées
    retrait = next(l for l in imp.lignes if l.type == "retrait")
    assert retrait.categorie.nom == "Retrait d'espèces"

    salt_ligne = next(l for l in imp.lignes if l.marchand == "Salt Mobile SA")
    denner = next(l for l in imp.lignes if l.cle_marchand == "DENNER SATELLIT")
    ajoutees, rapprochees = confirmer_import(imp, {
        salt_ligne.id: {"action": "rapprocher"},
        denner.id: {"categorie_id": ref["telecom"].id, "memoriser": True},  # (catégorie quelconque pour le test)
    })
    assert rapprochees == 3
    # 14 lignes - 3 rapprochées = 11 nouvelles, + 4 arrondis
    assert ajoutees == 11 + 4
    for p in (p_sunrise, p_salt, p_ordre):
        db.session.refresh(p)
        assert p.rapproche and p.empreinte and p.libelle_banque
    assert db.session.query(Paiement).filter_by(type="arrondi").count() == 4
    assert db.session.query(RegleCategorie).filter_by(cle_marchand="DENNER SATELLIT").one().categorie_id == ref["telecom"].id
    assert imp.statut == "termine"

    # réimporter le même fichier : tout est déjà là
    imp2 = preparer_import("releve.csv", fichier(), None)
    assert {l.etat for l in imp2.lignes} == {"doublon"}
    assert confirmer_import(imp2, {}) == (0, 0)

    # un autre Denner : la catégorie est proposée grâce à la règle apprise
    autre = LIGNES[:1] + [f"{IBAN};2026-11-02 00:00:00.0;Achat Denner Payerne 01.11.2026, 18:25, No carte X;-22;1;2026-11-02 00:00:00.0"]
    imp3 = preparer_import("nov.csv", fichier(autre), None)
    assert imp3.lignes[0].categorie_id == ref["telecom"].id


def test_pages_et_totaux(client, ref):
    ref["compte"].iban = IBAN
    db.session.commit()
    r = client.post("/imports/", data={"fichier": (__import__("io").BytesIO(fichier()), "releve.csv")},
                    content_type="multipart/form-data")
    assert r.status_code == 302
    iid = db.session.query(ImportReleve).one().id
    page = client.get(f"/imports/{iid}").get_data(as_text=True)
    assert "Nouvelles transactions (14)" in page and "+ arrondi 0.30" in page
    r = client.post(f"/imports/{iid}/confirmer", data={"memoriser": "on"})
    assert r.status_code == 302

    # Paiements : seulement les paiements et ordres (ici les 3 importés « Paiement … » / « Ordre permanent … »)
    page = client.get("/paiements/?mois=2026-10").get_data(as_text=True)
    assert "Sunrise" in page and "BILLETTERIE" not in page and "Denner" not in page

    # Toutes les transactions
    page = html.unescape(client.get("/transactions/?mois=2026-10").get_data(as_text=True))
    assert "Denner" in page and "Arrondi épargne" in page
    # dépenses = sorties sans transferts ni arrondis
    depenses = Decimal("49.70") + Decimal("15.30") + 2 * Decimal("4.82") + 200 + 100 + 4 + Decimal("80.70") + 1800 \
        + Decimal("68.40") + Decimal("109.13")
    assert f"CHF {depenses:,.2f}".replace(",", "'") in page
    assert "CHF 5'029.95" in page  # revenus : salaire + remboursement
    page = client.get("/transactions/?mois=2026-10&famille=carte_twint").get_data(as_text=True)
    assert "Denner" in page and "Sunrise" not in page

    # Rapports
    f = Filtres(debut=date(2026, 10, 1), fin=date(2026, 10, 31))
    assert synthese(f, "type")["total"] == depenses
    f.mouvement = "revenus"
    assert synthese(f, "type")["total"] == Decimal("5029.95")
    f.mouvement = "transferts"
    assert synthese(f, "type")["total"] == Decimal("1500") + Decimal("0.30") + Decimal("0.70") + 2 * Decimal("0.18")
    f = Filtres(debut=date(2026, 10, 1), fin=date(2026, 10, 31), famille="carte_twint")
    lignes = {l["groupes"][0]: l["total"] for l in synthese(f, "categorie")["lignes"]}
    assert "(à classer)" in lignes
    assert client.get("/rapports/?mouvement=revenus&famille=revenus").status_code == 200

    # Classer une transaction importée
    p = db.session.query(Paiement).filter(Paiement.libelle_banque.like("Achat Denner%")).one()
    r = client.post(f"/transactions/{p.id}/classer", data={"categorie_id": ref["logement"].id, "memoriser": "on"})
    assert r.status_code == 302
    db.session.refresh(p)
    assert p.categorie_id == ref["logement"].id
    assert db.session.query(RegleCategorie).filter_by(cle_marchand="DENNER SATELLIT").one()
    assert client.get(f"/paiements/{p.id}/modifier").status_code == 302  # redirigé vers « Classer »

    # Supprimer une ligne importée (brouillon) : gardée barrée, pas recréée au prochain import
    r = client.post(f"/paiements/{p.id}/supprimer", data={})
    assert r.status_code == 302
    db.session.refresh(p)
    assert p.supprime
    r = client.post("/imports/", data={"fichier": (__import__("io").BytesIO(fichier()), "releve.csv")},
                    content_type="multipart/form-data")
    imp2 = db.session.query(ImportReleve).order_by(ImportReleve.id.desc()).first()
    assert {l.etat for l in imp2.lignes} == {"doublon"}

    # Valider tout le mois depuis la page Transactions
    r = client.post("/transactions/valider-mois", data={"mois": "2026-10"})
    assert db.session.query(Paiement).filter_by(statut="brouillon", supprime=False).count() == 0
