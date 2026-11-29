# Mes paiements

Application web locale (Python, Flask, PostgreSQL) pour saisir ses paiements mensuels et en faire des rapports.

## Fonctions

- **Paiements** : saisie par mois (compte, fournisseur, catégorie, description, date, montant, devise CHF/EUR,
  ordre permanent ou paiement manuel). Les comptes, fournisseurs, catégories et descriptions s'ajoutent
  directement depuis le formulaire avec le bouton « + ». Les descriptions proposées dépendent du fournisseur et de
  la catégorie.
- **EUR** : pour un paiement en EUR, on saisit aussi le montant CHF débité (visible dans l'e-banking). Tous les
  totaux sont en CHF.
- **Ordres permanents** : définis une fois (en début d'année), puis générés mois par mois avec le bouton
  « Générer les ordres permanents ». Changer le montant d'un ordre ne touche pas les paiements déjà générés.
- **Validation** : « Valider le mois » valide les brouillons. Un paiement validé reste modifiable ou supprimable,
  mais une note est obligatoire ; les anciennes valeurs sont gardées dans l'historique et le paiement affiche
  « Modifié ». Un paiement validé supprimé reste visible (barré, « Supprimé ») et n'est plus compté.
- **Rapports** : synthèse par compte, fournisseur, catégorie, description, type, mois ou année (deux niveaux
  possibles), comparaison mois par mois entre deux années, comparaison année par année. Tableaux, graphiques,
  exports Excel et CSV, graphique en image.

## Installation sur le Mac

Prérequis : Python 3.10 ou plus récent, Postgres.app démarré.

```bash
cd ~/AgenticAI/Payments
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app creer-base     # crée la base « paiements » si elle n'existe pas
flask --app app db upgrade     # crée ou met à jour les tables
```

## Lancer l'application

```bash
cd ~/AgenticAI/Payments
source .venv/bin/activate
python run.py
```

Puis ouvrir <http://127.0.0.1:5001>. (Le port 5000 est occupé par AirPlay sur macOS.)

Par défaut l'application se connecte à `postgresql+psycopg://localhost:5432/paiements`. Pour une autre base,
définir la variable `DATABASE_URL`.

## Tests

Les tests utilisent une base séparée, `paiements_test`, vidée à chaque test :

```bash
createdb paiements_test        # une seule fois (psql/createdb : voir Postgres.app)
python -m pytest
```

## Structure

| Dossier | Contenu |
| --- | --- |
| `app/models.py` | Tables : compte, fournisseur, categorie, description, ordre_permanent, paiement, paiement_historique |
| `app/services.py` | Règles : saisie, ordres permanents, validation, modifications et suppressions avec historique |
| `app/rapports.py` | Requêtes de rapports et exports |
| `app/routes/` | Pages web |
| `app/templates/`, `app/static/` | Interface (Chart.js est inclus localement, aucun accès Internet nécessaire) |
| `migrations/` | Migrations de la base (Alembic) |
| `tests/` | Tests automatiques |

L'import des relevés CSV Raiffeisen viendra dans une prochaine étape.
