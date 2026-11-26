#!/usr/bin/env bash
# Lanceur de GeneaTree. Usage : ./geneatree.sh [fichier.ged]
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
export PYTHONPATH="$DIR${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m geneatree "$@"
