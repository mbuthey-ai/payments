#!/bin/bash
# Double-cliquer sur ce fichier pour arrêter « Mes paiements ».
PIDS=$(lsof -ti tcp:5001 -sTCP:LISTEN)
if [ -z "$PIDS" ]; then
  echo "L'application n'était pas démarrée."
else
  kill $PIDS && echo "Application arrêtée."
fi
sleep 2
