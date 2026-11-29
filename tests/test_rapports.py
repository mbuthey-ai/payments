import io
from datetime import date
from decimal import Decimal

from openpyxl import load_workbook

from app import db
from app.models import Paiement
from app.rapports import Filtres, comparaison_annuelle, comparaison_mensuelle, synthese


def ajouter(ref, jour, montant, fournisseur="swisscom", devise="CHF", chf=None, statut="valide", supprime=False):
    desc = ref["abo"] if fournisseur == "swisscom" else ref["loyer"]
    p = Paiement(date=jour, montant=Decimal(montant), devise=devise,
                 montant_chf=Decimal(chf if chf is not None else montant),
                 compte_id=ref["compte"].id, fournisseur_id=ref[fournisseur].id,
                 categorie_id=desc.categorie_id, description_id=desc.id, statut=statut, supprime=supprime)
    db.session.add(p)
    db.session.commit()
    return p


def donnees(ref):
    ajouter(ref, date(2025, 1, 10), "70")
    ajouter(ref, date(2026, 1, 10), "80")
    ajouter(ref, date(2026, 2, 10), "80")
    ajouter(ref, date(2026, 1, 31), "1800", fournisseur="regie")
    ajouter(ref, date(2026, 2, 28), "100", devise="EUR", chf="95")
    ajouter(ref, date(2026, 2, 15), "999", supprime=True)
    ajouter(ref, date(2026, 2, 16), "5", statut="brouillon")


def test_synthese_par_categorie(app, ref):
    donnees(ref)
    r = synthese(Filtres(debut=date(2026, 1, 1), fin=date(2026, 12, 31)), "categorie")
    totaux = {l["groupes"][0]: l["total"] for l in r["lignes"]}
    assert totaux == {"Logement": Decimal("1800"), "Télécom": Decimal("260")}  # 80+80+95+5, sans le supprimé
    assert r["total"] == Decimal("2060")
    assert r["lignes"][0]["groupes"] == ["Logement"]  # tri décroissant


def test_synthese_filtres_devise_statut(app, ref):
    donnees(ref)
    periode = dict(debut=date(2026, 1, 1), fin=date(2026, 12, 31))
    assert synthese(Filtres(**periode, devise="EUR"), "categorie")["total"] == Decimal("100")
    assert synthese(Filtres(**periode, statut="valide"), "categorie")["total"] == Decimal("2055")


def test_synthese_deux_niveaux_par_mois(app, ref):
    donnees(ref)
    r = synthese(Filtres(debut=date(2026, 1, 1), fin=date(2026, 12, 31)), "mois", "categorie")
    assert r["entetes"] == ["Mois", "Catégorie"]
    assert r["graphique"]["labels"] == ["Janvier 2026", "Février 2026"]


def test_comparaison_mensuelle(app, ref):
    donnees(ref)
    r = comparaison_mensuelle(Filtres(), 2026, 2025)
    janvier = r["lignes"][0]
    assert janvier["a"] == Decimal("1880") and janvier["b"] == Decimal("70")
    assert janvier["delta"] == Decimal("1810")
    assert r["lignes"][2]["pct"] is None  # mars : rien en 2025


def test_comparaison_annuelle(app, ref):
    donnees(ref)
    r = comparaison_annuelle(Filtres(), 2025, 2026)
    assert [l["a"] for l in r["lignes"]] == [Decimal("70"), Decimal("2060")]


def test_exports(client, ref):
    donnees(ref)
    r = client.get("/rapports/?vue=synthese&periode=annee&annee=2026&groupe1=categorie&export=csv")
    texte = r.data.decode("utf-8-sig")
    assert r.mimetype == "text/csv" and "Logement;1;1800.00" in texte
    r = client.get("/rapports/?vue=mensuelle&annee=2026&annee_ref=2025&export=xlsx")
    ws = load_workbook(io.BytesIO(r.data)).active
    assert ws["A1"].value == "Mois" and ws["A2"].value == "Janvier" and ws["B2"].value == 1880
    for vue in ("synthese", "mensuelle", "annuelle"):
        assert client.get(f"/rapports/?vue={vue}").status_code == 200
