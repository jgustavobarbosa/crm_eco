#!/usr/bin/env bash
# Inicialização do serviço web no Render (ou em qualquer servidor).
# 1) aplica as migrações; 2) se BOOTSTRAP_EMAIL e BOOTSTRAP_PASSWORD existirem, cria o admin
#    e os dados do HemoDigital (idempotente); 3) sobe a API.
set -euo pipefail
alembic upgrade head
if [[ -n "${BOOTSTRAP_EMAIL:-}" && -n "${BOOTSTRAP_PASSWORD:-}" ]]; then
  python -m app.bootstrap || echo "AVISO: bootstrap não concluído; veja a mensagem acima."
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
