#!/usr/bin/env bash
# Instalação automática do CRM (ECOIA, InnovaIA…) numa VPS que já roda outros serviços.
#
# Uso (a partir da pasta do repositório clonado, por exemplo /opt/crm-ecoia):
#   sudo bash deploy/vps/install.sh
#
# Opções por variável de ambiente (todas opcionais; o script pergunta o que faltar):
#   CRM_DOMAIN=crm.ecoia360.online  ADMIN_EMAIL=...  ADMIN_NAME=...  ADMIN_PASSWORD=...
#   CRM_INSTANCE=crm-innovaia  BRAND=innovaia  (segunda empresa na mesma VPS, em outra pasta)
#   CRM_PORT=8080   SKIP_PROXY=1 (não mexe no proxy)   SKIP_CRON=1 (não cria backup diário)
#   ASSUME_YES=1 (não pede confirmações)   SKIP_BUILD=1 (usa imagem já construída)
#
# Segurança: não altera nenhum site existente. Só cria arquivos novos (pasta do CRM, um bloco
# novo no Nginx para o domínio do CRM, uma linha nova no cron). Se o teste do Nginx falhar,
# o bloco novo é removido e nada é recarregado. Pode ser executado de novo sem duplicar nada.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
ENV_FILE="$HERE/.env"
LOG="$REPO/install.log"

c_ok() { printf '\033[32m✔ %s\033[0m\n' "$*"; }
c_info() { printf '\033[36m➜ %s\033[0m\n' "$*"; }
c_warn() { printf '\033[33m! %s\033[0m\n' "$*"; }
die() { printf '\033[31m✘ %s\033[0m\n' "$*" >&2; exit 1; }
ask() { # ask VAR "Pergunta" [padrão]
  local __var="$1" __q="$2" __def="${3:-}" __ans
  if [[ -n "${!__var:-}" ]]; then return; fi
  read -r -p "$__q${__def:+ [$__def]}: " __ans </dev/tty
  printf -v "$__var" '%s' "${__ans:-$__def}"
}
confirm() {
  [[ "${ASSUME_YES:-}" == "1" ]] && return 0
  local a; read -r -p "$1 [s/N]: " a </dev/tty; [[ "$a" =~ ^[sSyY] ]]
}
rand() { openssl rand -base64 48 | tr -d '/+=\n' | cut -c1-"${1:-40}"; }
set_env() { # set_env CHAVE valor  (cria ou substitui no .env)
  local k="$1" v="$2"
  if grep -q "^$k=" "$ENV_FILE" 2>/dev/null; then
    local tmp; tmp="$(mktemp)"
    awk -v k="$k" -v v="$v" -F= 'BEGIN{OFS="="} $1==k{print k"="v; next} {print}' "$ENV_FILE" > "$tmp"
    cat "$tmp" > "$ENV_FILE"; rm -f "$tmp"
  else
    printf '%s=%s\n' "$k" "$v" >> "$ENV_FILE"
  fi
}
get_env() { grep -E "^$1=" "$ENV_FILE" 2>/dev/null | head -1 | cut -d= -f2- | sed -E 's/[[:space:]]+#.*$//; s/[[:space:]]+$//' || true; }
compose() { (cd "$HERE" && docker compose "$@"); }

exec > >(tee -a "$LOG") 2>&1
echo "===== $(date -Is) instalação do CRM ====="
[[ $EUID -eq 0 ]] || die "Rode com sudo: sudo bash deploy/vps/install.sh"
[[ -f "$HERE/docker-compose.yml" ]] || die "Rode a partir do repositório clonado (não achei deploy/vps/docker-compose.yml)."

# ---------------------------------------------------------------- 1. Diagnóstico
c_info "1/8 Diagnóstico (somente leitura)"
command -v openssl >/dev/null || die "openssl não encontrado (apt install openssl)."
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  c_warn "Docker ou o plugin 'docker compose' não está instalado para o root."
  OTHER_RT="$(pgrep -a 'dockerd|containerd|podman' 2>/dev/null || true; ls /run/user/*/docker.sock 2>/dev/null || true)"
  if [[ -n "$OTHER_RT" ]]; then
    c_warn "Encontrei outro motor de containers rodando (provavelmente de outro usuário):"
    echo "$OTHER_RT" | sed 's/^/     /'
    c_warn "Instalar o Docker do sistema não para esses containers, mas confirme com quem os mantém."
  fi
  if confirm "Instalar o Docker agora (script oficial get.docker.com)? Não afeta outros serviços."; then
    curl -fsSL https://get.docker.com | sh
  else
    die "Instale o Docker e rode o script de novo."
  fi
fi
if ! docker info >/dev/null 2>&1; then
  c_info "Iniciando o serviço do Docker"
  systemctl enable --now docker 2>/dev/null || service docker start 2>/dev/null || true
  sleep 3
  docker info >/dev/null 2>&1 || die "O Docker está instalado mas não responde (systemctl status docker)."
fi
c_ok "Docker $(docker --version | awk '{print $3}' | tr -d ,) e $(docker compose version --short 2>/dev/null || echo compose)"

PROXY="nenhum"
LISTEN80="$(ss -tlnpH '( sport = :80 or sport = :443 )' 2>/dev/null || true)"
if echo "$LISTEN80" | grep -q '"nginx"'; then PROXY="nginx"
elif echo "$LISTEN80" | grep -qE '"(apache2|httpd)"'; then PROXY="apache"
elif echo "$LISTEN80" | grep -q '"docker-proxy"'; then PROXY="docker"
elif echo "$LISTEN80" | grep -q '"caddy"'; then PROXY="caddy"
elif [[ -n "$LISTEN80" ]]; then PROXY="outro"
fi
c_ok "Proxy nas portas 80/443: $PROXY"
MEM_FREE_MB=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
DISK_FREE_GB=$(df -BG --output=avail "$REPO" | tail -1 | tr -dc 0-9)
c_ok "Memória disponível: ${MEM_FREE_MB} MB · Disco livre: ${DISK_FREE_GB} GB"
(( MEM_FREE_MB >= 600 )) || c_warn "Pouca memória livre; o CRM usa cerca de 250 MB (limite máximo 1,3 GB)."
(( DISK_FREE_GB >= 2 )) || die "Menos de 2 GB livres em disco."

# ---------------------------------------------------------------- 2. Perguntas
c_info "2/8 Configuração"
[[ -f "$ENV_FILE" ]] || cp "$HERE/.env.example" "$ENV_FILE"
chmod 600 "$ENV_FILE"

CRM_INSTANCE="${CRM_INSTANCE:-$(get_env CRM_INSTANCE)}"; CRM_INSTANCE="${CRM_INSTANCE:-crm-ecoia}"
[[ "$CRM_INSTANCE" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || die "CRM_INSTANCE inválido (use letras minúsculas, números e hífen)."
BRAND="${BRAND:-$(get_env BRAND)}"; BRAND="${BRAND:-ecoia}"
NGINX_SITE_NAME="$CRM_INSTANCE"
set_env CRM_INSTANCE "$CRM_INSTANCE"
set_env BRAND "$BRAND"
c_ok "Instalação: $CRM_INSTANCE (marca: $BRAND)"

CRM_DOMAIN="${CRM_DOMAIN:-$(get_env CRM_DOMAIN)}"
DEFAULT_DOMAIN="crm.ecoia360.online"; [[ "$BRAND" == "innovaia" ]] && DEFAULT_DOMAIN="crm.innovaia.tech"
ask CRM_DOMAIN "Endereço do CRM" "$DEFAULT_DOMAIN"

CRM_PORT="${CRM_PORT:-$(get_env CRM_PORT)}"
port_busy() { ss -tlnH "( sport = :$1 )" | grep -q . ; }
mine_on_port() { docker ps --filter "name=^${CRM_INSTANCE}-web-1$" --format '{{.Ports}}' | grep -q ":$1->"; }
if [[ -z "$CRM_PORT" ]] || { port_busy "$CRM_PORT" && ! mine_on_port "$CRM_PORT"; }; then
  for p in $(seq 8080 8099); do
    if ! port_busy "$p" || mine_on_port "$p"; then CRM_PORT=$p; break; fi
  done
fi
[[ -n "$CRM_PORT" ]] || die "Nenhuma porta livre entre 8080 e 8099."
c_ok "Porta interna do CRM: 127.0.0.1:$CRM_PORT"

set_env CRM_DOMAIN "$CRM_DOMAIN"
set_env CRM_PORT "$CRM_PORT"
set_env CRM_BIND "127.0.0.1"
set_env COOKIE_SECURE "true"
valid_secret() { [[ "$1" =~ ^[A-Za-z0-9_-]{32,}$ ]]; }
if ! valid_secret "$(get_env POSTGRES_PASSWORD)"; then
  if docker volume inspect "${CRM_INSTANCE}_pgdata" >/dev/null 2>&1; then
    die "POSTGRES_PASSWORD inválida no .env, mas o banco já existe. Restaure a senha original no .env."
  fi
  set_env POSTGRES_PASSWORD "$(rand 40)"
fi
valid_secret "$(get_env JWT_SECRET)" || set_env JWT_SECRET "$(rand 64)"

NEED_ADMIN=1
if docker ps -a --format '{{.Names}}' | grep -qx "${CRM_INSTANCE}-db-1"; then
  if compose exec -T db psql -U crm -d crm -tAc "select count(*) from users where role='admin'" 2>/dev/null | grep -qv '^0$'; then
    NEED_ADMIN=0
  fi
fi
if [[ $NEED_ADMIN == 1 ]]; then
  ADMIN_EMAIL="${ADMIN_EMAIL:-}"; ADMIN_NAME="${ADMIN_NAME:-}"
  ask ADMIN_EMAIL "E-mail do administrador (seu login)"
  ask ADMIN_NAME "Seu nome" "Administrador"
  ADMIN_PASSWORD="${ADMIN_PASSWORD:-}"
  while (( ${#ADMIN_PASSWORD} < 12 )); do
    read -r -s -p "Senha do administrador (12+ caracteres): " ADMIN_PASSWORD </dev/tty; echo
    (( ${#ADMIN_PASSWORD} >= 12 )) || c_warn "Muito curta, tente de novo."
  done
  [[ "$ADMIN_EMAIL" == *@* ]] || die "E-mail inválido."
  set_env BOOTSTRAP_EMAIL "$ADMIN_EMAIL"
  set_env BOOTSTRAP_NAME "$ADMIN_NAME"
  set_env BOOTSTRAP_PASSWORD "$ADMIN_PASSWORD"
else
  c_ok "Administrador já existe; mantendo."
  set_env BOOTSTRAP_PASSWORD ""
fi
ADMIN_EMAIL="${ADMIN_EMAIL:-$(get_env BOOTSTRAP_EMAIL)}"

# ---------------------------------------------------------------- 3. Subir containers
c_info "3/8 Construindo e subindo os containers (pode levar alguns minutos)"
COMPOSE_FILES=(-f docker-compose.yml)
if [[ -n "$(get_env PROXY_NETWORK)" ]]; then COMPOSE_FILES+=(-f docker-compose.proxy-net.yml); fi
if [[ "${SKIP_BUILD:-}" == "1" ]]; then compose "${COMPOSE_FILES[@]}" up -d; else compose "${COMPOSE_FILES[@]}" up -d --build; fi

# ---------------------------------------------------------------- 4. Saúde
c_info "4/8 Aguardando o CRM responder"
ok=0
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$CRM_PORT/healthz" >/dev/null 2>&1; then ok=1; break; fi
  sleep 3
done
[[ $ok == 1 ]] || { compose logs --tail 50 web; die "O CRM não respondeu. Veja os logs acima."; }
c_ok "CRM respondendo em http://127.0.0.1:$CRM_PORT/healthz"

# ---------------------------------------------------------------- 5. Remover senha de bootstrap
c_info "5/8 Limpando a senha inicial do arquivo .env"
if [[ -n "$(get_env BOOTSTRAP_PASSWORD)" ]]; then
  if compose logs web 2>/dev/null | grep -qE "Administrador criado|Administrador já existia"; then
    set_env BOOTSTRAP_PASSWORD ""
    compose "${COMPOSE_FILES[@]}" up -d >/dev/null
    c_ok "Senha removida do .env (o administrador continua criado)."
  else
    c_warn "Não confirmei a criação do administrador; veja: docker compose logs web"
  fi
fi

# ---------------------------------------------------------------- 6. DNS
c_info "6/8 Conferindo o DNS de $CRM_DOMAIN"
PUBLIC_IP="$(curl -fsS4 --max-time 8 https://api.ipify.org 2>/dev/null || curl -fsS4 --max-time 8 https://ifconfig.me 2>/dev/null || true)"
DNS_IP="$(getent ahostsv4 "$CRM_DOMAIN" 2>/dev/null | awk 'NR==1{print $1}' || true)"
DNS_OK=0
if [[ -n "$PUBLIC_IP" && "$DNS_IP" == "$PUBLIC_IP" ]]; then
  DNS_OK=1; c_ok "$CRM_DOMAIN aponta para esta VPS ($PUBLIC_IP)."
else
  c_warn "$CRM_DOMAIN aponta para '${DNS_IP:-nada}', e esta VPS é '${PUBLIC_IP:-?}'."
  c_warn "Crie no DNS um registro A: nome 'crm' → ${PUBLIC_IP:-IP da VPS}. O HTTPS só é emitido depois disso."
fi

# ---------------------------------------------------------------- 7. Proxy + HTTPS
c_info "7/8 Publicação com HTTPS"
if [[ "${SKIP_PROXY:-}" == "1" ]]; then
  c_warn "SKIP_PROXY=1: não mexi no proxy."
elif [[ "$PROXY" == "nginx" ]]; then
  if [[ -d /etc/nginx/sites-available ]]; then
    SITE="/etc/nginx/sites-available/$NGINX_SITE_NAME"; LINK="/etc/nginx/sites-enabled/$NGINX_SITE_NAME"
  else
    SITE="/etc/nginx/conf.d/$NGINX_SITE_NAME.conf"; LINK=""
  fi
  if grep -rqs "server_name[^;]*\b$CRM_DOMAIN\b" /etc/nginx --exclude="$(basename "$SITE")"; then
    c_warn "Já existe outra configuração do Nginx com $CRM_DOMAIN. Não vou criar outra; revise manualmente."
  else
    NEW_SITE=0
    if [[ ! -f "$SITE" ]]; then NEW_SITE=1; fi
    if ! grep -qs "managed-by-certbot\|ssl_certificate" "$SITE"; then
      cat > "$SITE" <<EOF
# CRM $CRM_INSTANCE (criado por deploy/vps/install.sh). Remover: apague este arquivo e recarregue o Nginx.
server {
    listen 80;
    server_name $CRM_DOMAIN;
    client_max_body_size 2m;
    location / {
        proxy_pass http://127.0.0.1:$CRM_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
EOF
      [[ -n "$LINK" ]] && ln -sf "$SITE" "$LINK"
    fi
    if nginx -t 2>&1 | tee /dev/stderr | grep -q "test is successful"; then
      { systemctl reload nginx 2>/dev/null || nginx -s reload; } && c_ok "Nginx recarregado (os outros sites não foram alterados)."
    else
      c_warn "Teste do Nginx falhou; removendo o bloco novo e NÃO recarregando."
      if [[ $NEW_SITE == 1 ]]; then rm -f "$SITE"; [[ -n "$LINK" ]] && rm -f "$LINK"; fi
      die "Corrija o erro do Nginx acima (que pode já existir antes do CRM) e rode o script de novo."
    fi
    if [[ $DNS_OK == 1 ]]; then
      CERTBOT=""
      for cb in /snap/bin/certbot certbot; do
        if command -v "$cb" >/dev/null && "$cb" --version >/dev/null 2>&1; then CERTBOT="$cb"; break; fi
      done
      if [[ -z "$CERTBOT" ]]; then
        c_info "certbot ausente ou quebrado; instalando a versão oficial via snap (não remove o antigo)"
        if command -v snap >/dev/null && snap install --classic certbot; then CERTBOT=/snap/bin/certbot
        else c_warn "Não consegui instalar o certbot."; fi
      fi
      if [[ -n "$CERTBOT" ]]; then
        "$CERTBOT" --nginx -d "$CRM_DOMAIN" --non-interactive --agree-tos -m "$ADMIN_EMAIL" --redirect --keep-until-expiring \
          && c_ok "HTTPS ativo em https://$CRM_DOMAIN" \
          || c_warn "Certbot falhou. Confira o DNS e rode: sudo $CERTBOT --nginx -d $CRM_DOMAIN"
      fi
    else
      c_warn "HTTPS pendente: quando o DNS apontar, rode: sudo bash deploy/vps/install.sh (ou sudo certbot --nginx -d $CRM_DOMAIN)"
    fi
  fi
elif [[ "$PROXY" == "nenhum" ]] && confirm "Nada usa as portas 80/443. Subir o Caddy do CRM nelas, com HTTPS automático?"; then
  compose "${COMPOSE_FILES[@]}" --profile caddy up -d caddy && c_ok "Caddy ativo; o certificado sai assim que o DNS apontar para esta VPS."
else
  c_warn "Proxy detectado: '$PROXY'. Não configuro esse tipo automaticamente."
  echo "   Aponte $CRM_DOMAIN para http://127.0.0.1:$CRM_PORT no seu proxy."
  echo "   Proxy em Docker (Nginx Proxy Manager/Traefik/Caddy): defina PROXY_NETWORK no .env,"
  echo "   rode este script de novo e encaminhe para ${CRM_INSTANCE}-web-1:8000. Veja GUIA-HOSTINGER.md."
fi

# ---------------------------------------------------------------- 8. Backup diário
c_info "8/8 Backup diário"
if [[ "${SKIP_CRON:-}" == "1" ]]; then
  c_warn "SKIP_CRON=1: sem backup automático."
else
  LINE="0 3 * * * $HERE/backup.sh >> $REPO/backup.log 2>&1"
  if ! command -v crontab >/dev/null; then
    c_warn "crontab não encontrado; agende manualmente: $LINE"
  elif crontab -l 2>/dev/null | grep -Fq "$HERE/backup.sh"; then
    c_ok "Backup já agendado."
  else
    (crontab -l 2>/dev/null || true; echo "$LINE") | crontab -
    c_ok "Backup diário às 03:00 adicionado ao cron do root (linhas existentes preservadas)."
  fi
  "$HERE/backup.sh" && c_ok "Primeiro backup feito em $HERE/backups/"
fi

echo
c_ok "Instalação concluída."
echo "   Endereço: https://$CRM_DOMAIN  (enquanto o HTTPS não sai, só funciona pelo túnel/localhost)"
echo "   Login: ${ADMIN_EMAIL:-o administrador já existente}"
echo "   Logs: cd $HERE && docker compose logs -f web"
echo "   Log desta instalação: $LOG"
