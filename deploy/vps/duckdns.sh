#!/usr/bin/env bash
# Mantém o subdomínio DuckDNS apontando para o IP da VPS.
# Cron (a cada 5 min):  */5 * * * * /caminho/crm_eco/deploy/vps/duckdns.sh >/dev/null 2>&1
set -euo pipefail
cd "$(dirname "$0")"
set -a; source .env; set +a
: "${DUCKDNS_SUBDOMAIN:?defina DUCKDNS_SUBDOMAIN no .env}" "${DUCKDNS_TOKEN:?defina DUCKDNS_TOKEN no .env}"
curl -fsS "https://www.duckdns.org/update?domains=${DUCKDNS_SUBDOMAIN}&token=${DUCKDNS_TOKEN}&ip="
echo
