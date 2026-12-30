#!/bin/bash
set -u
. ~/.previsoes.env
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -sf -H "X-Chave: $CHAVE" "$API/nos.php" -o "$tmp/_lista.json" || { echo "$(date -u +%FT%TZ) falha a obter nos.php"; exit 1; }
python3 - "$tmp" <<'PY'
import json, sys
pasta = sys.argv[1]
for no in json.load(open(pasta + "/_lista.json"))["nos"]:
    for k in ("latitude", "longitude"):
        try: no[k] = float(no[k])
        except (TypeError, ValueError): pass
    json.dump({"no": no}, open(f"{pasta}/{no['no_id']}.json", "w"))
PY
cd ~/smartlight_ai || exit 1
for f in "$tmp"/no*.json; do
  id=$(basename "$f" .json)
  for espera in 0 20 60 120 240; do
    sleep "$espera"
    python3 -m ai.src.adquirir_previsao_meteorologica --historico "$f" --no "$id" | grep -E "Nó|Dia alvo|JSON guardado" && continue 2
    echo "$(date -u +%FT%TZ) nova tentativa no $id"
  done
  echo "$(date -u +%FT%TZ) falha no $id"
done
