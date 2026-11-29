# Mes paiements – Documentation de référence

Ce document décrit en détail ce que fait l'application. Il sert de référence : chaque évolution future y est
décrite, et le **journal des modifications** (dernière section) en garde la trace.

- **Version actuelle :** 1.4 (29.11.2026)
- **Dépôt :** <https://github.com/mbuthey-ai/payments>
- **Dossier local :** `~/AgenticAI/Payments`

---

## 1. Objectif

Saisir à la main tous ses paiements mensuels, suivre lesquels sont des ordres permanents et lesquels sont des
paiements manuels, puis analyser les dépenses par compte, fournisseur, catégorie et période.

Depuis la version 1.3, le relevé mensuel Raiffeisen (CSV) peut être importé : les dépenses par carte et Twint,
les revenus, les transferts et les arrondis rejoignent les paiements saisis, sans doublons.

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

**Le plus simple :** double-cliquer sur **`Lancer Mes paiements.command`** dans le dossier
`~/AgenticAI/Payments` (Finder). Le fichier :

1. ouvre simplement le navigateur si l'application tourne déjà ;
2. démarre Postgres.app s'il n'est pas lancé, et attend que la base réponde ;
3. démarre l'application en arrière-plan (journal dans `app.log`) ;
4. ouvre <http://127.0.0.1:5001> dès qu'elle répond.

La fenêtre du Terminal peut ensuite être fermée : l'application continue de tourner. En cas de problème, la fenêtre
reste ouverte avec le message d'erreur.

Pour l'arrêter : double-cliquer sur **`Arrêter Mes paiements.command`** (ou `kill $(lsof -ti tcp:5001 -sTCP:LISTEN)` dans le
Terminal).

La première fois, macOS peut refuser d'ouvrir le fichier : clic droit sur le fichier, puis « Ouvrir », puis
confirmer. Astuce : glisser le fichier dans le Dock pour lancer l'application d'un clic.

**À la main**, dans le Terminal :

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
| Toutes les transactions | Tout ce qui passe sur les comptes : paiements, carte, Twint, revenus, transferts… (section 10) |
| Importer | Import d'un relevé bancaire CSV (section 9) |
| Rapports | Synthèses, comparaisons, exports |
| Comptes | Liste des comptes bancaires |
| Fournisseurs | Liste des fournisseurs |
| Catégories | Liste des catégories |
| Descriptions | Descriptions proposées par fournisseur et catégorie |

## 5. Paiements

### 5.1 Page du mois

Adresse : `/paiements/?mois=AAAA-MM`. Par défaut, le mois en cours.

Cette page ne montre que les **paiements manuels et les ordres permanents** (type `manuel` ou `ordre_permanent`),
qu'ils aient été saisis ou importés. Les achats par carte et Twint, les revenus et les transferts sont dans
« Toutes les transactions » (section 10).

- **Navigation :** flèches ‹ › pour le mois précédent ou suivant, ou choix direct d'un mois.
- **Tuiles de totaux :** total du mois, total des ordres permanents, total des paiements manuels, et montant payé
  en EUR s'il y en a. Tous les totaux sont en CHF et excluent les paiements supprimés.
- **Tableau :** date, compte, fournisseur, catégorie, description (« — » si vide), type, montant dans sa devise, montant CHF,
  statut et actions (Modifier, Supprimer, Historique).
- **Badges de statut :** « Brouillon », « Validé », « Modifié » (lien vers l'historique), « Supprimé »,
  « Importé » (ligne créée par un import) et « Rapproché » (paiement saisi retrouvé dans un relevé).
- **Ligne importée sans fournisseur :** le nom du bénéficiaire lu dans le relevé est affiché, et la catégorie
  montre « à classer » tant qu'elle n'est pas choisie. « Modifier » ouvre alors la page de classement (10.3).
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
| Mouvements | Dépenses (par défaut), Revenus et remboursements, Transferts et arrondis |
| Origine | Toutes, ou une famille : Paiements et ordres permanents, Carte et Twint, Autres, … |
| Type | Tous, ou un type précis (manuel, ordre permanent, carte, Twint, retrait…) |
| Devise | Toutes (montants en CHF), CHF seulement, EUR seulement (montants en EUR) |
| Statut | Brouillons et validés, ou validés seulement |

Les paiements supprimés ne sont **jamais** comptés.

**Dépenses** = toutes les sorties d'argent **sauf** les transferts vers les autres comptes et les arrondis
d'épargne, qui ne sont pas des dépenses. Choisir l'origine « Paiements et ordres permanents » donne les mêmes
chiffres qu'avant l'import ; « Carte et Twint » isole les achats du quotidien. Les transactions sans catégorie
sont regroupées sous « (à classer) ».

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

## 9. Import des relevés bancaires

Adresse : `/imports/` (menu « Importer », ou bouton « Importer un relevé » dans Toutes les transactions).

### 9.1 Fichier accepté

Export CSV de l'e-banking **Raiffeisen Suisse**, tel quel : séparateur `;`, colonnes
`IBAN;Booked At;Text;Credit/Debit Amount;Balance;Valuta Date`. Les lignes de suite (IBAN vide) complètent le
libellé de l'opération précédente. L'encodage (Windows ou UTF-8) est reconnu seul. Un autre fichier est refusé avec
un message clair. Taille maximale : 10 Mo.

Le compte est trouvé grâce à l'**IBAN** du fichier. La première fois, si aucun compte n'a cet IBAN, l'application
demande de choisir le compte et lui mémorise l'IBAN (champ « IBAN » de la page Comptes).

### 9.2 Lecture de chaque opération

- **Date :** la date de comptabilisation (« Booked At »), comme sur le relevé. La date d'achat reste lisible dans le
  libellé.
- **Montant et sens :** négatif = sortie (`debit`), positif = entrée (`credit`). Le montant est enregistré en CHF.
- **Devise étrangère :** pour « EUR 3.50, taux de change 0.9491 », le montant EUR est gardé pour information
  (`devise_origine`, `montant_origine`).
- **Arrondi d'épargne :** « y compris le montant de l'arrondi de CHF 0.30 en faveur de Compte épargne… ». Le
  montant de l'achat est diminué de l'arrondi, et l'arrondi devient une transaction séparée de type
  « Arrondi épargne » (catégorie « Épargne (arrondis) »). Le total des deux est égal au débit du relevé.
- **Type**, d'après le début du libellé :

| Début du libellé | Type | Famille |
| --- | --- | --- |
| Paiement … | Paiement manuel (`manuel`) | Paiements et ordres permanents |
| Ordre permanent … | Ordre permanent (`ordre_permanent`) | Paiements et ordres permanents |
| Achat … (carte de débit) | Carte (`carte`) | Carte et Twint |
| Achat TWINT … / Paiement TWINT … | Twint (`twint`) | Carte et Twint |
| SEPA LSV … | Prélèvement LSV (`prelevement`) | Autres |
| Retrait … | Retrait d'espèces (`retrait`) | Autres |
| Prix du paquet … | Frais bancaires (`frais`) | Autres |
| Crédit … | Revenu (`revenu`) | Revenus et remboursements |
| Remboursement achat … | Remboursement (`remboursement`) | Revenus et remboursements |
| Transfert … | Transfert entre comptes (`transfert`) | Transferts et arrondis |
| (arrondi, voir plus haut) | Arrondi épargne (`arrondi`) | Transferts et arrondis |
| autre texte | `revenu` pour une entrée, `autre` pour une sortie | |

- **Marchand :** le nom lu dans le libellé (par ex. « Denner Satellit 5095 » pour un achat par carte).
- **Empreinte :** chaque opération reçoit une empreinte unique (IBAN, date, libellé, montant, et rang si deux
  opérations sont strictement identiques le même jour). Elle empêche d'importer deux fois la même opération.

### 9.3 Aperçu avant enregistrement

Rien n'est enregistré tant que l'aperçu n'est pas confirmé. Chaque opération est rangée dans l'une de ces
sections :

| Section | Signification | Décision proposée |
| --- | --- | --- |
| **À confirmer** | Un paiement saisi a le même montant, mais la date ou le fournisseur ne correspondent pas assez. Le paiement saisi est affiché à côté. | À choisir obligatoirement : « C'est le même paiement », « Nouvelle transaction » ou « Ignorer » |
| **Nouvelles transactions** | Aucun paiement saisi correspondant. | Ajouter (ou Ignorer) |
| **Déjà saisies (rapprochées)** | Correspond à un paiement saisi à la main. | Rapprocher (ou Ajouter / Ignorer) |
| **Déjà importées** | L'empreinte existe déjà : ligne d'un import précédent. | Rien n'est fait |

**Règle de rapprochement** avec les paiements saisis à la main (non supprimés et pas encore rapprochés) : même
compte, même sens, montant CHF saisi égal au débit du relevé (arrondi compris), et date à ±15 jours.

- Un seul candidat à 4 jours ou moins **et** un nom cohérent (fournisseur saisi présent dans le libellé) :
  « Déjà saisie ».
- Sinon (date plus éloignée, nom différent, ou plusieurs candidats) : « À confirmer ».

**Catégorie proposée** pour chaque nouvelle ligne :

- la catégorie apprise pour ce marchand lors d'un import précédent (voir 9.4) ;
- sinon une catégorie automatique selon le type : « Retrait d'espèces », « Transferts », « Frais bancaires »,
  « Revenus », « Épargne (arrondis) ». Ces catégories sont créées au besoin ;
- sinon « À classer ». La catégorie peut être choisie directement dans l'aperçu.

Le fournisseur est repris s'il existe déjà un fournisseur au nom correspondant. Sinon la ligne n'a pas de
fournisseur (autorisé pour les lignes importées).

« Annuler l'import » abandonne l'aperçu sans rien enregistrer.

### 9.4 Enregistrement

« Enregistrer l'import » applique les décisions :

- **Rapprocher :** le paiement saisi est conservé tel quel. Il reçoit le libellé du relevé, la date de
  comptabilisation, l'empreinte et le badge « Rapproché ». Aucune nouvelle ligne n'est créée.
- **Ajouter :** une transaction est créée avec `source = import`, statut « Brouillon », plus la transaction
  d'arrondi s'il y en a une.
- **Ignorer :** rien n'est créé (la ligne pourra être reproposée par un import futur).
- **Mémoriser les catégories** (case cochée par défaut) : la catégorie choisie pour un marchand sera proposée la
  prochaine fois (table `regle_categorie`).

L'historique des imports (fichier, compte, période, nombre de lignes ajoutées et rapprochées) est affiché sur la
page Importer.

## 10. Toutes les transactions

Adresse : `/transactions/?mois=AAAA-MM`.

### 10.1 Page du mois

- **Tuiles :** Dépenses (sorties sans transferts ni arrondis), dont carte et Twint, Revenus (revenus et
  remboursements), Transferts et arrondis.
- **Alerte :** nombre de transactions sans catégorie, avec un lien qui les affiche.
- **Filtres :**
  - Afficher : toutes, ou une famille (Paiements et ordres permanents, Carte et Twint, Autres, Revenus et
    remboursements, Transferts et arrondis) ;
  - Compte ;
  - Catégorie (ou « À classer ») ;
  - Recherche dans le fournisseur, la description, la catégorie et le libellé du relevé.
- **Tableau :** date, compte, libellé (fournisseur et description, ou nom du marchand avec le libellé du relevé en
  petit), type, catégorie, montant CHF (négatif pour une sortie, vert pour une entrée), statut et actions.
- **« Valider le mois » :** valide tous les brouillons du mois, tous types confondus.

### 10.2 Types de transactions

| Type | Libellé affiché | Sens habituel |
| --- | --- | --- |
| `manuel` | Paiement manuel | sortie |
| `ordre_permanent` | Ordre permanent | sortie |
| `carte` | Carte | sortie |
| `twint` | Twint | sortie |
| `prelevement` | Prélèvement (LSV) | sortie |
| `retrait` | Retrait d'espèces | sortie |
| `frais` | Frais bancaires | sortie |
| `transfert` | Transfert | sortie |
| `arrondi` | Arrondi épargne | sortie |
| `revenu` | Revenu | entrée |
| `remboursement` | Remboursement | entrée |
| `autre` | Autre | les deux |

### 10.3 Classer une transaction importée

« Classer » ouvre un formulaire simple : catégorie (obligatoire), fournisseur et description (facultatifs), avec le
libellé complet du relevé. « Enregistrer et classer la suivante » passe directement à la transaction suivante sans
catégorie. La catégorie choisie est mémorisée pour ce marchand. Pour une transaction validée, une note est
obligatoire et la modification est enregistrée dans l'historique, comme pour un paiement.

**Suppression :** une transaction importée est toujours supprimée de façon logique (barrée), même en brouillon,
pour qu'un nouvel import du même relevé ne la recrée pas. La note est facultative pour un brouillon.

## 11. Modèle de données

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
| categorie_id | → categorie | Obligatoire sauf si `source = import` (« à classer ») |
| description_id | → description | Facultative |
| type | voir 10.2 | |
| sens | `debit` / `credit` | Sortie ou entrée d'argent. `debit` par défaut |
| ordre_permanent_id | → ordre_permanent | Ordre d'origine, si généré |
| statut | `brouillon` / `valide` | |
| valide_le | date et heure | |
| modifie, modifie_le | booléen, date et heure | Marqueur « Modifié » |
| supprime, supprime_le | booléen, date et heure | Suppression logique |
| source | `saisie` / `import` | Saisie à la main ou créé par un import |
| libelle_banque | texte | Libellé complet du relevé |
| date_comptable | date | Date de comptabilisation du relevé |
| devise_origine, montant_origine | texte, décimal | Montant en devise étrangère, pour information |
| import_id | → import_releve | Import qui a créé ou rapproché la ligne |
| empreinte | texte, unique | Empreinte de l'opération du relevé (anti-doublon) |
| rapproche | booléen | Paiement saisi retrouvé dans un relevé |

### paiement_historique
| Colonne | Type | Remarque |
| --- | --- | --- |
| id | entier | Clé |
| paiement_id | → paiement | Indexé |
| action | `modification` / `suppression` | |
| date | date et heure | |
| anciennes_valeurs | JSON | `{"Montant": {"avant": "79.90", "apres": "89.90"}, …}` avec des valeurs lisibles (noms, pas des numéros) |
| note | texte | Obligatoire |

### import_releve
| Colonne | Type | Remarque |
| --- | --- | --- |
| id | entier | Clé |
| fichier, banque, iban | texte | Nom du fichier, « Raiffeisen », IBAN lu |
| compte_id | → compte | |
| date_import | date et heure | |
| periode_debut, periode_fin | date | Première et dernière opération |
| statut | `apercu` / `termine` / `annule` | |
| nb_lignes, nb_ajoutees, nb_rapprochees | entier | |

### import_ligne
Une ligne par opération lue, pour l'aperçu : date, date_comptable, libelle, montant, sens, arrondi, devise_origine,
montant_origine, type, marchand, cle_marchand, empreinte, etat (`nouveau` / `rapproche` / `incertain` /
`doublon`), paiement_id (paiement saisi correspondant), categorie_id et fournisseur_id proposés.

### regle_categorie
| Colonne | Type | Remarque |
| --- | --- | --- |
| cle_marchand | texte, unique | Nom du marchand simplifié (majuscules, sans chiffres, 4 mots au plus), par ex. `DENNER SATELLIT` |
| categorie_id | → categorie | Catégorie à proposer |
| fournisseur_id | → fournisseur | Facultatif |

La base vérifie elle-même les règles essentielles : montants positifs, devises CHF/EUR, valeurs de type, sens,
statut et source, jour entre 1 et 31, fournisseur et catégorie obligatoires pour une saisie manuelle, empreinte
unique.

## 12. Organisation du code

| Fichier ou dossier | Contenu |
| --- | --- |
| `run.py` | Lancement sur 127.0.0.1:5001 |
| `Lancer Mes paiements.command` | Lanceur à double-cliquer (Postgres.app, application, navigateur) |
| `Arrêter Mes paiements.command` | Arrête l'application (port 5001) |
| `app/__init__.py` | Création de l'application, configuration |
| `app/models.py` | Tables (section 11) |
| `app/services.py` | Règles métier : lecture et contrôle du formulaire, création, modification avec historique, suppression, génération des ordres permanents, validation du mois |
| `app/rapports.py` | Requêtes de rapports et exports CSV / Excel |
| `app/filters.py` | Formats d'affichage : `1'234.50`, `29.11.2026`, noms des mois |
| `app/cli.py` | Commande `flask --app app creer-base` |
| `app/routes/paiements.py` | Pages Paiements |
| `app/routes/ordres.py` | Pages Ordres permanents |
| `app/routes/transactions.py` | Page Toutes les transactions et classement |
| `app/routes/imports.py` | Pages Importer et aperçu de l'import |
| `app/importation.py` | Lecture du CSV Raiffeisen, classement par type, rapprochement, enregistrement de l'import |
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

30 tests couvrent : formats de montants, saisie et contrôles, description facultative (paiements et ordres), EUR et montant CHF, ajout rapide et liste des
descriptions, génération des ordres permanents (doublons, période, actif, fin de mois, changement de montant),
validation du mois, modification avec note et historique, suppression d'un brouillon et d'un paiement validé,
rapports (synthèse, filtres, comparaisons) et exports, ainsi que l'import (lecture et classement d'un relevé
fictif, IBAN et choix du compte, rapprochement, arrondis, doublons à la réimportation, catégories apprises, pages et
totaux). Les tests utilisent un relevé fictif : aucun vrai relevé n'est jamais mis dans le dépôt.

## 13. Évolutions prévues

- Aucune pour l'instant. Idées possibles : traiter la facture de carte de crédit (Swisscard) comme un transfert
  plutôt qu'une dépense ; importer les relevés d'autres banques.

## 14. Journal des modifications

Ajouter une entrée en haut de ce tableau pour chaque évolution, et mettre à jour les sections concernées
ci-dessus.

| Version | Date | Modification |
| --- | --- | --- |
| 1.4 | 29.11.2026 | Lanceur à double-cliquer `Lancer Mes paiements.command` et fichier `Arrêter Mes paiements.command` (section 3). |
| 1.3 | 29.11.2026 | Import des relevés CSV Raiffeisen avec aperçu, rapprochement des paiements saisis, arrondis d'épargne séparés et catégories apprises par marchand (section 9). Nouvelle page « Toutes les transactions » avec filtres et classement (section 10). Nouveaux types de transactions et sens débit/crédit. Rapports : filtres Mouvements et Origine ; les transferts et arrondis ne comptent plus comme dépenses. Migration `c3d4e5f6a7b8`. |
| 1.2 | 29.11.2026 | La description devient aussi facultative pour les ordres permanents. Un ordre sans description génère des paiements sans description. Migration `b2c3d4e5f6a7`. |
| 1.1 | 29.11.2026 | La description d'un paiement devient facultative (saisie et modification). Les paiements sans description affichent « — » et sont regroupés sous « (sans description) » dans les rapports. Migration `a1b2c3d4e5f6`. |
| 1.0 | 29.11.2026 | Première version : saisie des paiements, listes avec ajout rapide, ordres permanents générés mois par mois, validation du mois, modifications et suppressions avec note et historique, rapports (synthèse, mois par mois, année par année) avec graphiques et exports Excel/CSV. ([PR #1](https://github.com/mbuthey-ai/payments/pull/1)) |
