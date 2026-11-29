# Mes paiements – Documentation de référence

Ce document décrit en détail ce que fait l'application. Il sert de référence : chaque évolution future y est
décrite, et le **journal des modifications** (dernière section) en garde la trace.

- **Version actuelle :** 1.2 (29.11.2026)
- **Dépôt :** <https://github.com/mbuthey-ai/payments>
- **Dossier local :** `~/AgenticAI/Payments`

---

## 1. Objectif

Saisir à la main tous ses paiements mensuels, suivre lesquels sont des ordres permanents et lesquels sont des
paiements manuels, puis analyser les dépenses par compte, fournisseur, catégorie et période.

L'application tourne uniquement sur le Mac de l'utilisateur. Il n'y a pas d'accès depuis Internet, pas de
connexion utilisateur et un seul utilisateur. L'interface est entièrement en français.

## 2. Technique

| Élément | Choix |
| --- | --- |
| Langage | Python 3.10 ou plus récent (3.12 sur le Mac) |
| Framework web | Flask 3, pages générées côté serveur (Jinja) |
| Base de données | PostgreSQL (Postgres.app), base `paiements` sur `localhost:5432` |
| Accès aux données | SQLAlchemy (Flask-SQLAlchemy) |
| Migrations | Alembic (Flask-Migrate), dossier `migrations/` |
| Graphiques | Chart.js 4, inclus dans `app/static/` (aucun accès Internet nécessaire) |
| Export Excel | openpyxl |
| Tests | pytest, sur une base séparée `paiements_test` |
| Adresse | <http://127.0.0.1:5001> (le port 5000 est pris par AirPlay sur macOS) |

## 3. Démarrage et installation

### Lancer l'application

```bash
cd ~/AgenticAI/Payments
source .venv/bin/activate
python run.py
```

Puis ouvrir <http://127.0.0.1:5001>. Pour arrêter : `Ctrl+C` dans le Terminal (ou `kill <PID>` si elle tourne en
arrière-plan).

### Première installation (déjà faite)

```bash
cd ~/AgenticAI/Payments
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app creer-base     # crée la base « paiements » si elle n'existe pas
flask --app app db upgrade     # crée ou met à jour les tables
```

### Après une mise à jour du code

```bash
cd ~/AgenticAI/Payments
git pull
source .venv/bin/activate
pip install -r requirements.txt
flask --app app db upgrade
```

Puis relancer l'application.

### Configuration

| Variable | Rôle | Valeur par défaut |
| --- | --- | --- |
| `DATABASE_URL` | Base de données à utiliser | `postgresql+psycopg://localhost:5432/paiements` |
| `SECRET_KEY` | Clé des messages de confirmation | Générée au démarrage |

## 4. Navigation

La barre du haut donne accès à toutes les pages :

| Menu | Page |
| --- | --- |
| Paiements | Liste des paiements d'un mois (page d'accueil) |
| Ordres permanents | Définition des ordres permanents |
| Rapports | Synthèses, comparaisons, exports |
| Comptes | Liste des comptes bancaires |
| Fournisseurs | Liste des fournisseurs |
| Catégories | Liste des catégories |
| Descriptions | Descriptions proposées par fournisseur et catégorie |

## 5. Paiements

### 5.1 Page du mois

Adresse : `/paiements/?mois=AAAA-MM`. Par défaut, le mois en cours.

- **Navigation :** flèches ‹ › pour le mois précédent ou suivant, ou choix direct d'un mois.
- **Tuiles de totaux :** total du mois, total des ordres permanents, total des paiements manuels, et montant payé
  en EUR s'il y en a. Tous les totaux sont en CHF et excluent les paiements supprimés.
- **Tableau :** date, compte, fournisseur, catégorie, description (« — » si vide), type, montant dans sa devise, montant CHF,
  statut et actions (Modifier, Supprimer, Historique).
- **Badges de statut :** « Brouillon », « Validé », « Modifié » (lien vers l'historique), « Supprimé ».
  Un paiement supprimé reste affiché, barré et grisé.
- **Alerte :** si des paiements en EUR n'ont pas encore de montant CHF, un message rouge l'indique et la cellule
  affiche « à compléter ».
- **Boutons :**
  - « Générer les ordres permanents (n) » : n = nombre d'ordres actifs pas encore ajoutés ce mois. Voir 6.2.
  - « Nouveau paiement ».
  - « Valider le mois (n brouillons) » en bas de page. Voir 5.4.

### 5.2 Saisie d'un paiement

Adresse : `/paiements/nouveau`.

| Champ | Saisie | Règles |
| --- | --- | --- |
| Compte | Liste + bouton « + » | Obligatoire. Le compte bancaire débité. |
| Date | Calendrier | Obligatoire. Par défaut aujourd'hui (ou le 1er du mois affiché). |
| Fournisseur | Liste + bouton « + » | Obligatoire pour une saisie manuelle. Pourra être vide pour un paiement importé. |
| Catégorie | Liste + bouton « + » | Obligatoire. |
| Description | Liste + bouton « + » | **Facultative** (« — Aucune — » par défaut). La liste ne montre que les descriptions du fournisseur **et** de la catégorie choisis. Si une description est choisie, elle doit appartenir à ce fournisseur et cette catégorie. |
| Montant | Nombre | Obligatoire, supérieur à 0. Accepte `1250.50`, `1250,50` et `1'250.50`. |
| Devise | CHF / EUR | CHF par défaut. |
| Montant CHF | Nombre | Visible et obligatoire seulement en EUR : le montant débité en CHF, tel qu'affiché dans l'e-banking. En CHF, il est égal au montant. |
| Type | Paiement manuel / Ordre permanent | Paiement manuel par défaut. |

- **Ajout rapide « + » :** ouvre une petite fenêtre pour ajouter un compte, un fournisseur, une catégorie ou une
  description sans quitter le formulaire. Le nouvel élément est aussitôt choisi. Si le nom existe déjà
  (majuscules ignorées), l'élément existant est réutilisé et réactivé s'il était désactivé. Une nouvelle
  description est rattachée au fournisseur et à la catégorie choisis.
- **Boutons :** « Enregistrer » (retour au mois) et « Enregistrer et saisir un autre » (nouveau formulaire avec la
  même date et le même compte).
- Un nouveau paiement est toujours un **brouillon**.
- En cas d'erreur, le formulaire est réaffiché avec la saisie conservée et le message sous le champ concerné.

### 5.3 Modification d'un paiement

Adresse : `/paiements/<id>/modifier`. Même formulaire que la saisie.

- **Brouillon :** modification libre, sans note ni historique.
- **Validé :** un champ « Note de modification (obligatoire) » apparaît. À l'enregistrement :
  - chaque champ changé est enregistré dans l'historique avec son ancienne et sa nouvelle valeur, la date et la
    note ;
  - le paiement reçoit le badge « Modifié » et la date de dernière modification.
  - Si rien n'a changé, aucun historique n'est créé.
- **Supprimé :** ne peut plus être modifié.

### 5.4 Validation du mois

Le bouton « Valider le mois » valide tous les brouillons du mois (après confirmation). Chaque paiement passe au
statut « Validé » avec la date de validation.

La validation est refusée tant qu'un paiement en EUR du mois n'a pas de montant CHF.

Un paiement validé reste modifiable et supprimable, mais toujours avec une note et une trace dans l'historique.

### 5.5 Suppression d'un paiement

Adresse : `/paiements/<id>/supprimer`.

- **Brouillon :** effacé définitivement, sans note.
- **Validé :** une note est obligatoire. Le paiement n'est pas effacé :
  - il est marqué « Supprimé » avec la date, affiché barré, et reçoit aussi le marqueur « Modifié » ;
  - l'historique garde toutes ses valeurs au moment de la suppression, avec la note ;
  - il est exclu de tous les totaux, de la page du mois comme des rapports ;
  - il ne peut plus être modifié.

### 5.6 Historique d'un paiement

Adresse : `/paiements/<id>/historique`. Accessible par le lien « Historique » ou le badge « Modifié ».

Affiche la date de saisie, la date de validation, puis chaque modification ou suppression (de la plus récente à
la plus ancienne) avec sa date, sa note et un tableau « Champ / Ancienne valeur / Nouvelle valeur ».

## 6. Ordres permanents

### 6.1 Définition

Adresse : `/ordres-permanents/`. On saisit chaque ordre permanent une fois, en général en début d'année.

| Champ | Règles |
| --- | --- |
| Compte, Fournisseur, Catégorie | Obligatoires, avec ajout rapide « + » comme pour un paiement. |
| Description | **Facultative** (« — Aucune — » par défaut), avec ajout rapide « + ». Si elle est choisie, elle doit appartenir au fournisseur et à la catégorie. |
| Montant, Devise | Montant supérieur à 0, CHF ou EUR. |
| Jour du mois | 1 à 31. Pour un mois plus court, le dernier jour du mois est utilisé (31 → 28 ou 29 février). |
| Premier mois | Obligatoire (mois et année). |
| Dernier mois | Facultatif. Vide = sans fin. Doit suivre le premier mois. |
| Actif | Un ordre inactif n'est plus généré. |

La liste montre tous les ordres (actifs d'abord, « — » si sans description) et le total mensuel des ordres actifs
en CHF.

**Changer le montant :** on modifie l'ordre permanent lui-même. Les paiements déjà générés gardent leur montant ;
les mois générés ensuite utilisent le nouveau.

Un ordre permanent n'est jamais effacé : on le désactive ou on lui donne un dernier mois.

### 6.2 Génération mensuelle

Sur la page d'un mois, le bouton « Générer les ordres permanents » crée un paiement brouillon pour chaque ordre :

- actif,
- dont la période (premier mois → dernier mois) couvre ce mois,
- pas encore généré pour ce mois. Un ordre déjà généré, même si ce paiement a ensuite été supprimé, n'est pas
  recréé.

Le paiement créé reprend le compte, le fournisseur, la catégorie, la description, le montant et la devise de
l'ordre (sans description si l'ordre n'en a pas), avec le type « Ordre permanent » et un lien vers l'ordre. Pour un ordre en EUR, le montant CHF reste
« à compléter » : il faut modifier le paiement pour l'ajouter avant de valider le mois.

## 7. Listes (référentiels)

### 7.1 Comptes, fournisseurs, catégories

Adresses : `/listes/comptes`, `/listes/fournisseurs`, `/listes/categories`.

- **Ajouter :** nom obligatoire et unique (majuscules ignorées). Pour un compte : banque, IBAN et devise par défaut
  en plus.
- **Renommer / modifier :** directement dans le tableau, puis « Enregistrer ». Le nouveau nom apparaît aussi dans
  les anciens paiements.
- **Désactiver / Réactiver :** un élément désactivé n'apparaît plus dans les listes de saisie, mais reste dans les
  anciens paiements, les ordres permanents et les filtres de rapports. Rien n'est jamais effacé.

### 7.2 Descriptions

Adresse : `/listes/descriptions`.

Chaque description appartient à un couple **fournisseur + catégorie** (par exemple Swisscom + Télécom →
« Abonnement mobile »). Le même libellé ne peut exister qu'une fois par couple.

On peut filtrer par fournisseur et catégorie, ajouter, renommer, désactiver et réactiver.

## 8. Rapports

Adresse : `/rapports/`. Trois onglets, avec des filtres communs, un tableau, un graphique et des exports.

### 8.1 Filtres communs

| Filtre | Choix |
| --- | --- |
| Compte, Fournisseur, Catégorie | Tous ou un seul |
| Type | Tous, Paiement manuel, Ordre permanent |
| Devise | Toutes (montants en CHF), CHF seulement, EUR seulement (montants en EUR) |
| Statut | Brouillons et validés, ou validés seulement |

Les paiements supprimés ne sont **jamais** comptés.

### 8.2 Synthèse

- **Période :** un mois, une année ou une période libre (du … au …).
- **Regrouper par** puis **par** (deuxième niveau facultatif) : catégorie, compte, fournisseur, description, type,
  mois ou année.
- **Tableau :** une ligne par groupe avec le nombre de paiements et le total, puis le total général. Regroupés par
  description, les paiements sans description apparaissent sous « (sans description) ».
- **Tri :** chronologique si le premier regroupement est le mois ou l'année, sinon du plus gros au plus petit
  montant.
- **Graphique :** barres horizontales pour les catégories, comptes, fournisseurs… et barres verticales pour les
  mois et années (total du premier regroupement).

### 8.3 Mois par mois

Compare une année à une autre (par défaut l'année précédente) mois par mois : total de chaque année, écart en
montant et en %, et total annuel. Un écart positif (en rouge) signifie des dépenses en hausse, un écart négatif
(en vert) des dépenses en baisse. Le graphique montre les deux années côte à côte pour chaque mois.

### 8.4 Année par année

Pour une plage d'années (par défaut les cinq dernières) : total de chaque année et écart avec l'année précédente,
en montant et en %. Graphique en barres par année.

### 8.5 Exports

- **Exporter Excel :** fichier `.xlsx` du tableau affiché (en-têtes en gras, montants au format nombre, ligne de
  total en gras).
- **Exporter CSV :** séparateur `;` et encodage UTF-8 avec BOM, pour qu'Excel l'ouvre directement avec les
  accents.
- **Graphique en image :** télécharge le graphique en PNG.

Le fichier s'appelle `rapport-<vue>-<date>.xlsx` ou `.csv`.

## 9. Modèle de données

Sept tables PostgreSQL. Toutes ont aussi `created_at` et `updated_at`, sauf l'historique qui a sa propre date.

### compte
| Colonne | Type | Remarque |
| --- | --- | --- |
| id | entier | Clé |
| nom | texte | Unique |
| banque, iban | texte | Facultatifs |
| devise_defaut | CHF / EUR | CHF par défaut |
| actif | booléen | |

### fournisseur, categorie
| Colonne | Type | Remarque |
| --- | --- | --- |
| id | entier | Clé |
| nom | texte | Unique |
| actif | booléen | |

### description
| Colonne | Type | Remarque |
| --- | --- | --- |
| id | entier | Clé |
| libelle | texte | |
| fournisseur_id | → fournisseur | Obligatoire |
| categorie_id | → categorie | Obligatoire |
| actif | booléen | |

Unique sur (libelle, fournisseur_id, categorie_id).

### ordre_permanent
| Colonne | Type | Remarque |
| --- | --- | --- |
| id | entier | Clé |
| compte_id, fournisseur_id, categorie_id | liens | Obligatoires |
| description_id | → description | Facultative |
| montant | décimal (12,2) | > 0 |
| devise | CHF / EUR | |
| jour_du_mois | entier | 1 à 31 |
| mois_debut | date | Toujours le 1er du mois |
| mois_fin | date | Facultatif, 1er du dernier mois |
| actif | booléen | |

### paiement
| Colonne | Type | Remarque |
| --- | --- | --- |
| id | entier | Clé |
| date | date | Indexée |
| montant | décimal (12,2) | > 0, dans la devise du paiement |
| devise | CHF / EUR | |
| montant_chf | décimal (12,2) | Utilisé pour tous les totaux. Vide seulement pour un ordre EUR pas encore complété. |
| compte_id | → compte | Obligatoire |
| fournisseur_id | → fournisseur | Obligatoire sauf si `source = import` |
| categorie_id | → categorie | Obligatoire |
| description_id | → description | Facultative |
| type | `manuel` / `ordre_permanent` | |
| ordre_permanent_id | → ordre_permanent | Ordre d'origine, si généré |
| statut | `brouillon` / `valide` | |
| valide_le | date et heure | |
| modifie, modifie_le | booléen, date et heure | Marqueur « Modifié » |
| supprime, supprime_le | booléen, date et heure | Suppression logique |
| source | `saisie` / `import` | `import` est réservé à l'import bancaire futur |

### paiement_historique
| Colonne | Type | Remarque |
| --- | --- | --- |
| id | entier | Clé |
| paiement_id | → paiement | Indexé |
| action | `modification` / `suppression` | |
| date | date et heure | |
| anciennes_valeurs | JSON | `{"Montant": {"avant": "79.90", "apres": "89.90"}, …}` avec des valeurs lisibles (noms, pas des numéros) |
| note | texte | Obligatoire |

La base vérifie elle-même les règles essentielles : montants positifs, devises CHF/EUR, valeurs de type, statut et
source, jour entre 1 et 31, fournisseur obligatoire pour une saisie manuelle.

## 10. Organisation du code

| Fichier ou dossier | Contenu |
| --- | --- |
| `run.py` | Lancement sur 127.0.0.1:5001 |
| `app/__init__.py` | Création de l'application, configuration |
| `app/models.py` | Tables (section 9) |
| `app/services.py` | Règles métier : lecture et contrôle du formulaire, création, modification avec historique, suppression, génération des ordres permanents, validation du mois |
| `app/rapports.py` | Requêtes de rapports et exports CSV / Excel |
| `app/filters.py` | Formats d'affichage : `1'234.50`, `29.11.2026`, noms des mois |
| `app/cli.py` | Commande `flask --app app creer-base` |
| `app/routes/paiements.py` | Pages Paiements |
| `app/routes/ordres.py` | Pages Ordres permanents |
| `app/routes/referentiels.py` | Pages Comptes, Fournisseurs, Catégories, Descriptions |
| `app/routes/rapports.py` | Page Rapports |
| `app/routes/api.py` | Points d'accès JSON : descriptions par fournisseur + catégorie, ajout rapide |
| `app/templates/` | Pages HTML |
| `app/static/` | Style, script de formulaire, Chart.js |
| `migrations/` | Migrations de la base |
| `tests/` | Tests automatiques |

### Tests

```bash
createdb paiements_test        # une seule fois
python -m pytest
```

25 tests couvrent : formats de montants, saisie et contrôles, description facultative (paiements et ordres), EUR et montant CHF, ajout rapide et liste des
descriptions, génération des ordres permanents (doublons, période, actif, fin de mois, changement de montant),
validation du mois, modification avec note et historique, suppression d'un brouillon et d'un paiement validé,
rapports (synthèse, filtres, comparaisons) et exports.

## 11. Évolutions prévues

- **Import des relevés bancaires Raiffeisen (CSV).** Le relevé mensuel contient les ordres permanents, les
  paiements par carte et les paiements Twint. L'import devra reconnaître les paiements déjà saisis (même compte,
  même montant, date proche), n'ajouter que les autres, et demander confirmation pour les cas douteux. Les lignes
  importées auront `source = import` et pourront ne pas avoir de fournisseur. À préciser à partir d'un exemple de
  fichier.

## 12. Journal des modifications

Ajouter une entrée en haut de ce tableau pour chaque évolution, et mettre à jour les sections concernées
ci-dessus.

| Version | Date | Modification |
| --- | --- | --- |
| 1.2 | 29.11.2026 | La description devient aussi facultative pour les ordres permanents. Un ordre sans description génère des paiements sans description. Migration `b2c3d4e5f6a7`. |
| 1.1 | 29.11.2026 | La description d'un paiement devient facultative (saisie et modification). Les paiements sans description affichent « — » et sont regroupés sous « (sans description) » dans les rapports. Migration `a1b2c3d4e5f6`. |
| 1.0 | 29.11.2026 | Première version : saisie des paiements, listes avec ajout rapide, ordres permanents générés mois par mois, validation du mois, modifications et suppressions avec note et historique, rapports (synthèse, mois par mois, année par année) avec graphiques et exports Excel/CSV. ([PR #1](https://github.com/mbuthey-ai/payments/pull/1)) |
