from datetime import date
from decimal import Decimal

import pytest

from app import db
from app.filters import montant
from app.models import OrdrePermanent, Paiement, PaiementHistorique
from app.services import (
    ErreurValidation, generer_ordres_permanents, lire_formulaire_paiement, modifier_paiement,
    supprimer_paiement, valider_mois,
)


def formulaire(ref, **extra):
    data = {
        "date": "2026-11-05", "montant": "79.90", "devise": "CHF",
        "compte_id": str(ref["compte"].id), "fournisseur_id": str(ref["swisscom"].id),
        "categorie_id": str(ref["telecom"].id), "description_id": str(ref["abo"].id), "type": "manuel",
    }
    data.update(extra)
    return data


def test_format_montant():
    assert montant(Decimal("1234567.5")) == "1'234'567.50"
    assert montant(12) == "12.00"
    assert montant(Decimal("-1000")) == "-1'000.00"


def test_saisie_paiement(client, ref):
    r = client.post("/paiements/nouveau", data=formulaire(ref))
    assert r.status_code == 302
    p = db.session.query(Paiement).one()
    assert p.montant == Decimal("79.90") and p.montant_chf == Decimal("79.90")
    assert p.statut == "brouillon" and p.source == "saisie"


def test_montants_suisses_acceptes(app, ref):
    d = lire_formulaire_paiement(formulaire(ref, montant="1'250,50"))
    assert not d.erreurs and d.montant == Decimal("1250.50")


def test_fournisseur_obligatoire(client, ref):
    r = client.post("/paiements/nouveau", data=formulaire(ref, fournisseur_id=""))
    assert r.status_code == 422
    assert "Choisissez un fournisseur" in r.get_data(as_text=True)


def test_description_doit_correspondre(client, ref):
    r = client.post("/paiements/nouveau", data=formulaire(ref, description_id=str(ref["loyer"].id)))
    assert r.status_code == 422


def test_eur_demande_montant_chf(client, ref):
    r = client.post("/paiements/nouveau", data=formulaire(ref, devise="EUR"))
    assert r.status_code == 422
    r = client.post("/paiements/nouveau", data=formulaire(ref, devise="EUR", montant_chf="75.10"))
    assert r.status_code == 302
    p = db.session.query(Paiement).one()
    assert p.montant == Decimal("79.90") and p.montant_chf == Decimal("75.10")


def test_api_descriptions_et_ajout(client, ref):
    r = client.get(f"/api/descriptions?fournisseur_id={ref['swisscom'].id}&categorie_id={ref['telecom'].id}")
    assert [d["nom"] for d in r.get_json()] == ["Abonnement mobile"]
    r = client.post("/api/descriptions", json={"nom": "Internet", "fournisseur_id": ref["swisscom"].id,
                                              "categorie_id": ref["telecom"].id})
    assert r.status_code == 201
    r = client.post("/api/fournisseurs", json={"nom": "swisscom"})  # existe déjà (casse ignorée)
    assert r.status_code == 200 and r.get_json()["id"] == ref["swisscom"].id
    r = client.post("/api/comptes", json={"nom": "PostFinance"})
    assert r.status_code == 201


def _ordre(ref, **kw):
    o = OrdrePermanent(compte_id=ref["compte"].id, fournisseur_id=ref["regie"].id,
                       categorie_id=ref["logement"].id, description_id=ref["loyer"].id,
                       montant=Decimal("1800"), devise="CHF", jour_du_mois=31,
                       mois_debut=date(2026, 1, 1), actif=True)
    for k, v in kw.items():
        setattr(o, k, v)
    db.session.add(o)
    db.session.commit()
    return o


def test_generation_ordres_une_seule_fois(app, ref):
    _ordre(ref)
    assert generer_ordres_permanents(date(2026, 2, 1)) == (1, 0)
    assert generer_ordres_permanents(date(2026, 2, 1)) == (0, 1)
    p = db.session.query(Paiement).one()
    assert p.date == date(2026, 2, 28)  # jour 31 -> dernier jour de février
    assert p.type == "ordre_permanent" and p.statut == "brouillon"


def test_generation_respecte_periode_et_actif(app, ref):
    _ordre(ref, mois_debut=date(2026, 3, 1), mois_fin=date(2026, 4, 1))
    _ordre(ref, actif=False)
    assert generer_ordres_permanents(date(2026, 2, 1)) == (0, 0)
    assert generer_ordres_permanents(date(2026, 4, 1)) == (1, 0)
    assert generer_ordres_permanents(date(2026, 5, 1)) == (0, 0)


def test_changement_montant_ordre_garde_le_passe(app, ref):
    o = _ordre(ref)
    generer_ordres_permanents(date(2026, 1, 1))
    o.montant = Decimal("1900")
    db.session.commit()
    generer_ordres_permanents(date(2026, 2, 1))
    montants = sorted(p.montant for p in db.session.query(Paiement))
    assert montants == [Decimal("1800"), Decimal("1900")]


def test_ordre_eur_bloque_validation_sans_chf(app, ref):
    _ordre(ref, devise="EUR")
    generer_ordres_permanents(date(2026, 1, 1))
    with pytest.raises(ErreurValidation):
        valider_mois(date(2026, 1, 1))


def _paiement_valide(client, ref):
    client.post("/paiements/nouveau", data=formulaire(ref))
    valider_mois(date(2026, 11, 1))
    return db.session.query(Paiement).one()


def test_modification_validee_demande_note_et_garde_historique(client, ref):
    p = _paiement_valide(client, ref)
    assert p.est_valide and p.valide_le

    r = client.post(f"/paiements/{p.id}/modifier", data=formulaire(ref, montant="89.90"))
    assert r.status_code == 422  # note manquante
    db.session.refresh(p)
    assert p.montant == Decimal("79.90") and not p.modifie

    r = client.post(f"/paiements/{p.id}/modifier", data=formulaire(ref, montant="89.90", note="Hausse de tarif"))
    assert r.status_code == 302
    db.session.refresh(p)
    assert p.montant == Decimal("89.90") and p.modifie and p.modifie_le
    h = db.session.query(PaiementHistorique).one()
    assert h.action == "modification" and h.note == "Hausse de tarif"
    assert h.anciennes_valeurs["Montant"] == {"avant": "79.90", "apres": "89.90"}
    assert "Hausse de tarif" in client.get(f"/paiements/{p.id}/historique").get_data(as_text=True)


def test_modifier_brouillon_sans_note_ni_historique(app, client, ref):
    client.post("/paiements/nouveau", data=formulaire(ref))
    p = db.session.query(Paiement).one()
    modifier_paiement(p, lire_formulaire_paiement(formulaire(ref, montant="10")), None)
    assert p.montant == Decimal("10.00") and not p.modifie
    assert db.session.query(PaiementHistorique).count() == 0


def test_suppression_brouillon_efface(app, client, ref):
    client.post("/paiements/nouveau", data=formulaire(ref))
    p = db.session.query(Paiement).one()
    assert supprimer_paiement(p, None) is True
    assert db.session.query(Paiement).count() == 0


def test_suppression_validee_soft_delete_exclue_des_totaux(client, ref):
    p = _paiement_valide(client, ref)
    r = client.post(f"/paiements/{p.id}/supprimer", data={"note": ""})
    assert r.status_code == 422
    r = client.post(f"/paiements/{p.id}/supprimer", data={"note": "Doublon"})
    assert r.status_code == 302
    db.session.refresh(p)
    assert p.supprime and p.modifie and p.supprime_le
    assert db.session.query(PaiementHistorique).one().action == "suppression"
    page = client.get("/paiements/?mois=2026-11").get_data(as_text=True)
    assert "Supprimé" in page and "CHF 0.00" in page
    # rapport : rien n'est compté
    r = client.get("/rapports/?vue=synthese&periode=annee&annee=2026&groupe1=categorie")
    assert "Aucun paiement" in r.get_data(as_text=True)


def test_pages_principales(client, ref):
    for url in ["/", "/paiements/", "/paiements/nouveau", "/ordres-permanents/", "/ordres-permanents/nouveau",
                "/listes/comptes", "/listes/fournisseurs", "/listes/categories", "/listes/descriptions",
                "/rapports/"]:
        r = client.get(url, follow_redirects=True)
        assert r.status_code == 200, url


def test_creer_ordre_par_formulaire(client, ref):
    r = client.post("/ordres-permanents/nouveau", data={
        "compte_id": ref["compte"].id, "fournisseur_id": ref["regie"].id, "categorie_id": ref["logement"].id,
        "description_id": ref["loyer"].id, "montant": "1800", "devise": "CHF", "jour_du_mois": "1",
        "mois_debut": "2026-01", "mois_fin": "", "actif": "on"})
    assert r.status_code == 302
    o = db.session.query(OrdrePermanent).one()
    r = client.post(f"/ordres-permanents/{o.id}/modifier", data={
        "compte_id": ref["compte"].id, "fournisseur_id": ref["regie"].id, "categorie_id": ref["logement"].id,
        "description_id": ref["loyer"].id, "montant": "-5", "devise": "CHF", "jour_du_mois": "1",
        "mois_debut": "2026-01", "actif": "on"})
    assert r.status_code == 422
    db.session.refresh(o)
    assert o.montant == Decimal("1800")
    r = client.post("/paiements/generer-ordres", data={"mois": "2026-03"})
    assert db.session.query(Paiement).count() == 1


def test_description_facultative(client, ref):
    r = client.post("/paiements/nouveau", data=formulaire(ref, description_id=""))
    assert r.status_code == 302
    p = db.session.query(Paiement).one()
    assert p.description_id is None
    page = client.get("/paiements/?mois=2026-11").get_data(as_text=True)
    assert "Swisscom" in page
    # rapport par description : regroupé sous « (sans description) »
    r = client.get("/rapports/?vue=synthese&periode=annee&annee=2026&groupe1=description")
    assert "(sans description)" in r.get_data(as_text=True)
    # une description choisie doit toujours correspondre au fournisseur + catégorie
    r = client.post("/paiements/nouveau", data=formulaire(ref, description_id=str(ref["loyer"].id)))
    assert r.status_code == 422
    # modification d'un paiement validé : retirer la description est tracé
    client.post("/paiements/nouveau", data=formulaire(ref))
    valider_mois(date(2026, 11, 1))
    p2 = db.session.query(Paiement).filter(Paiement.description_id.is_not(None)).one()
    r = client.post(f"/paiements/{p2.id}/modifier", data=formulaire(ref, description_id="", note="Pas utile"))
    assert r.status_code == 302
    h = db.session.query(PaiementHistorique).one()
    assert h.anciennes_valeurs["Description"] == {"avant": "Abonnement mobile", "apres": ""}
    assert client.get(f"/paiements/{p2.id}/historique").status_code == 200
    assert client.get(f"/paiements/{p.id}/supprimer").status_code == 200


def test_ordre_sans_description(client, ref):
    donnees = {
        "compte_id": ref["compte"].id, "fournisseur_id": ref["regie"].id, "categorie_id": ref["logement"].id,
        "description_id": "", "montant": "120", "devise": "CHF", "jour_du_mois": "30",
        "mois_debut": "2026-12", "mois_fin": "2027-12", "actif": "on"}
    r = client.post("/ordres-permanents/nouveau", data=donnees)
    assert r.status_code == 302
    o = db.session.query(OrdrePermanent).one()
    assert o.description_id is None
    assert client.get("/ordres-permanents/").status_code == 200
    assert client.get(f"/ordres-permanents/{o.id}/modifier").status_code == 200
    generer_ordres_permanents(date(2026, 12, 1))
    p = db.session.query(Paiement).one()
    assert p.description_id is None and p.date == date(2026, 12, 30)
    assert client.get("/paiements/?mois=2026-12").status_code == 200
    # une description d'un autre fournisseur reste refusée
    r = client.post("/ordres-permanents/nouveau", data=dict(donnees, description_id=ref["abo"].id))
    assert r.status_code == 422
