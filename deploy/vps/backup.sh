#!/usr/bin/env bash
# Backup diário do banco do CRM. Guarda os últimos 14 dias em ./backups.
# Cron (todo dia às 3h):  0 3 * * * /caminho/crm_eco/deploy/vps/backup.sh >> /var/log/crm-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p backups
arquivo="backups/crm-$(date +%Y%m%d-%H%M).sql.gz"
docker compose exec -T db pg_dump -U crm -d crm --no-owner | gzip > "$arquivo"
find backups -name 'crm-*.sql.gz' -mtime +14 -delete
echo "$(date -Is) backup ok: $arquivo"
# Restaurar (CUIDADO, sobrescreve):  gunzip -c backups/ARQUIVO.sql.gz | docker compose exec -T db psql -U crm -d crm
