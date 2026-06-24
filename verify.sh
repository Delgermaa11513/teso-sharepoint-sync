#!/usr/bin/env bash
# Проверка доступа к SharePoint после получения Entra-кредов.
# Запуск:  ./verify.sh   (читает значения из .env)
set -euo pipefail
cd "$(dirname "$0")"

set -a; source .env; set +a

if [[ "$GRAPH_TENANT_ID" == PASTE_* || "$GRAPH_CLIENT_ID" == PASTE_* || "$GRAPH_CLIENT_SECRET" == PASTE_* ]]; then
  echo "❌ В .env ещё не вставлены Entra-значения (GRAPH_TENANT_ID / CLIENT_ID / CLIENT_SECRET)."
  exit 1
fi

echo "1/3 Получаю токен Graph..."
TOKEN=$(curl -s -X POST "https://login.microsoftonline.com/${GRAPH_TENANT_ID}/oauth2/v2.0/token" \
  -d "client_id=${GRAPH_CLIENT_ID}" \
  -d "client_secret=${GRAPH_CLIENT_SECRET}" \
  -d "scope=https://graph.microsoft.com/.default" \
  -d "grant_type=client_credentials" \
  | python3 -c 'import sys,json;print(json.load(sys.stdin).get("access_token",""))')

if [[ -z "$TOKEN" ]]; then
  echo "❌ Токен не получен. Проверьте Tenant/Client/Secret и что выдан admin consent."
  exit 1
fi
echo "   ✅ токен получен"

echo "2/3 Проверяю доступ к сайту ${SHAREPOINT_SITE_PATH}..."
HTTP=$(curl -s -o /tmp/teso_site.json -w "%{http_code}" -H "Authorization: Bearer $TOKEN" \
  "https://graph.microsoft.com/v1.0/sites/${SHAREPOINT_HOSTNAME}:${SHAREPOINT_SITE_PATH}")
if [[ "$HTTP" != "200" ]]; then
  echo "❌ Доступ к сайту не получен (HTTP $HTTP). Не выдан read на сайт (Sites.Selected)?"
  cat /tmp/teso_site.json; exit 1
fi
SITE_ID=$(python3 -c 'import json;print(json.load(open("/tmp/teso_site.json"))["id"])')
echo "   ✅ сайт доступен: $SITE_ID"

echo "3/3 Список библиотек (document libraries):"
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://graph.microsoft.com/v1.0/sites/${SITE_ID}/drives" \
  | python3 -c 'import sys,json; [print("   -", d["name"]) for d in json.load(sys.stdin).get("value",[])]'

echo "✅ Всё готово: приложение читает этот сайт (read-only). Можно запускать ingestor/Airbyte."
