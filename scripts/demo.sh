#!/usr/bin/env bash
# Demo encadenada para la predefensa (Linux/macOS). Equivalente de demo.ps1.
# Requiere curl y jq. No depende de internet.
set -euo pipefail

API="${API:-http://127.0.0.1:8000}"

post()  { curl -fsS -H "Content-Type: application/json" -d "$2" "$API$1"; }
get()   { curl -fsS "$API$1"; }

echo "== 1. API en $API =="
get /salud >/dev/null || { echo "No hay API en $API. Levantala con 'uvicorn app.main:app --port 8000'."; exit 1; }

echo "== 2. Registrando piggymetrics local =="
repo_id=$(post /repositorios '{"nombre":"piggymetrics-demo","origen":"local","url":"piggymetrics"}' | jq -r .id)
echo "   repo id = $repo_id"

echo "== 3. Lanzando analisis =="
id=$(post /analisis "{\"repositorio_id\": $repo_id}" | jq -r .id)
echo "   analisis id = $id"

for _ in $(seq 1 60); do
    sleep 0.5
    estado=$(get "/analisis/$id" | jq -r .estado)
    [ "$estado" = "Completado" ] && break
    [ "$estado" = "Fallido" ] && { get "/analisis/$id" | jq .motivo_error; exit 1; }
done
echo "   Completado"

echo "== 4. Grafo =="
grafo=$(get "/analisis/$id/grafo")
nodos=$(echo "$grafo" | jq '[.elementos[] | select(.data.source == null)] | length')
aristas=$(echo "$grafo" | jq '[.elementos[] | select(.data.source != null)] | length')
echo "   $nodos elementos, $aristas relaciones"

echo "== 5. Evaluacion contra las dos referencias =="
for nombre in piggymetrics piggymetrics_microsecend; do
    ref=$(get "/referencias/$nombre")
    echo ""
    echo "   Referencia: $nombre"
    post "/analisis/$id/evaluacion" "$ref" | jq -r '
        ["caracteristica","VP","FP","FN","P","R","F1"],
        (.[] | [.caracteristica, .vp, .fp, .fn, .precision, .exhaustividad, .f1])
        | @tsv'
done

echo ""
echo "Abri la interfaz en $API/ (usa el id $id)."
