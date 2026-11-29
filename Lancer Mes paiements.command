#!/bin/bash
# Double-cliquer sur ce fichier dans le Finder pour démarrer « Mes paiements » et l'ouvrir dans le navigateur.
cd "$(dirname "$0")" || exit 1
URL="http://127.0.0.1:5001"
PORT=5001

echo "=== Mes paiements ==="

# 1. L'application tourne déjà ? On ouvre simplement le navigateur.
if lsof -ti tcp:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
  echo "L'application tourne déjà."
  open "$URL"
  exit 0
fi

# 2. PostgreSQL (Postgres.app) doit être démarré.
PG_ISREADY="/Applications/Postgres.app/Contents/Versions/latest/bin/pg_isready"
[ -x "$PG_ISREADY" ] || PG_ISREADY="$(command -v pg_isready)"
base_prete() { [ -n "$PG_ISREADY" ] && "$PG_ISREADY" -q -h localhost -p 5432; }
if ! base_prete; then
  echo "Démarrage de Postgres.app…"
  open -a Postgres 2>/dev/null
  for i in $(seq 1 20); do base_prete && break; sleep 1; done
fi
if ! base_prete; then
  echo "ERREUR : la base PostgreSQL ne répond pas. Ouvrez Postgres.app, cliquez sur « Start », puis relancez ce fichier."
  read -n 1 -s -r -p "Appuyez sur une touche pour fermer."
  exit 1
fi

# 3. Démarrer l'application en arrière-plan (elle continue si la fenêtre est fermée).
if [ ! -x .venv/bin/python ]; then
  echo "ERREUR : l'environnement Python (.venv) est introuvable dans $(pwd). Voir DOCUMENTATION.md, section 3."
  read -n 1 -s -r -p "Appuyez sur une touche pour fermer."
  exit 1
fi
echo "Démarrage de l'application…"
nohup .venv/bin/python run.py > app.log 2>&1 &

# 4. Attendre qu'elle réponde, puis ouvrir le navigateur.
for i in $(seq 1 20); do
  if curl -s -o /dev/null "$URL"; then
    echo "Prête : $URL"
    open "$URL"
    echo "Vous pouvez fermer cette fenêtre. Pour arrêter l'application : « Arrêter Mes paiements.command »."
    exit 0
  fi
  sleep 1
done
echo "ERREUR : l'application n'a pas démarré. Dernières lignes du journal (app.log) :"
tail -20 app.log
read -n 1 -s -r -p "Appuyez sur une touche pour fermer."
exit 1
