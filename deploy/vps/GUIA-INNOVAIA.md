# CRM da InnovaIA na mesma VPS, passo a passo

A InnovaIA usa **o mesmo código** do CRM da ECOIA, mas é uma instalação **totalmente separada**:
outra pasta, outro banco de dados, outros usuários, outro endereço (crm.innovaia.tech), outra logo.
Nada do que for cadastrado em um aparece no outro. O que muda entre os dois é só o arquivo
`deploy/vps/.env` de cada pasta.

| | ECOIA (já funcionando) | InnovaIA (nova) |
|---|---|---|
| Pasta na VPS | `/opt/crm-ecoia` | `/opt/crm-innovaia` |
| Endereço | crm.ecoia360.online | crm.innovaia.tech |
| `BRAND` | `ecoia` | `innovaia` |
| `CRM_INSTANCE` | `crm-ecoia` (padrão) | `crm-innovaia` |
| Porta interna | 127.0.0.1:8081 | a próxima livre (o instalador escolhe, provavelmente 8082) |
| Banco | volume `crm-ecoia_pgdata` | volume `crm-innovaia_pgdata` |

O analisador Ray IA (porta 8080), o site www.ecoia360.com.br e o CRM da ECOIA não são alterados.

## Passo 1. DNS (no painel onde o domínio innovaia.tech está registrado)

Crie um registro:

- Tipo: **A**
- Nome: **crm**
- Valor: **143.95.219.149**
- TTL: o padrão

Confira depois de alguns minutos, no seu computador: `nslookup crm.innovaia.tech` deve mostrar 143.95.219.149.
O site innovaia.tech continua como está; só o subdomínio `crm` aponta para a VPS.

## Passo 2. Baixar o código numa pasta nova da VPS

Entre na VPS como de costume e rode:

```bash
sudo git clone https://github.com/jgustavobarbosa/crminnovaia.git /opt/crm-innovaia
cd /opt/crm-innovaia/deploy/vps
sudo cp .env.example .env
sudo nano .env
```

(Se o repositório for privado, o `git clone` vai pedir usuário e token do GitHub, como foi com o da ECOIA.)

## Passo 3. Preencher o .env da InnovaIA

No `nano`, ajuste estas linhas (as outras podem ficar como estão):

```
CRM_INSTANCE=crm-innovaia
BRAND=innovaia
CRM_DOMAIN=crm.innovaia.tech
TENANT_NAME=InnovaIA
BOOTSTRAP_EMAIL=seu-email-de-admin-da-innovaia
BOOTSTRAP_NAME=Seu nome
```

Deixe `POSTGRES_PASSWORD`, `JWT_SECRET`, `BOOTSTRAP_PASSWORD` e `CRM_PORT` **em branco**: o
instalador gera senhas novas (diferentes das da ECOIA) e escolhe uma porta livre.
Salve com Ctrl+O, Enter, e saia com Ctrl+X.

**Não cole o conteúdo do .env nem senhas no chat.**

## Passo 4. Instalar

```bash
cd /opt/crm-innovaia
sudo bash deploy/vps/install.sh
```

O instalador:

1. confirma que é a instalação `crm-innovaia` com a marca `innovaia`;
2. escolhe uma porta livre (não usa 8080 nem 8081);
3. sobe o CRM e um PostgreSQL próprio, vazio;
4. cria o site `crm-innovaia` no Nginx, sem tocar nos outros, testa com `nginx -t` e emite o HTTPS;
5. agenda o backup diário desta pasta;
6. mostra no fim o endereço e a senha inicial do administrador (anote num lugar seguro).

Abra https://crm.innovaia.tech, entre com o e-mail de administrador e troque a senha.
O CRM da InnovaIA começa **sem projetos nem oportunidades**; cadastre os projetos da InnovaIA
em "Projetos" e a equipe em "Equipe".

## Passo 5. E-mail (opcional)

Para os alertas por e-mail saírem com o nome da InnovaIA, preencha no `.env` da InnovaIA os
dados SMTP da InnovaIA (`SMTP_HOST`, `SMTP_FROM=crm@innovaia.tech`, etc.) e rode:

```bash
cd /opt/crm-innovaia/deploy/vps && sudo docker compose up -d
```

## Atualizações: melhorou um, melhora o outro

O código é o mesmo. Toda melhoria entra primeiro no repositório da ECOIA (`crm_eco`, branch `main`)
e vale para as duas empresas. Para levar uma versão nova a cada CRM:

```bash
# ECOIA
cd /opt/crm-ecoia && sudo git pull && cd deploy/vps && sudo docker compose up -d --build

# InnovaIA
cd /opt/crm-innovaia && sudo git pull && cd deploy/vps && sudo docker compose up -d --build
```

O repositório `crminnovaia` recebe as mesmas melhorias do `crm_eco` (a sincronização é feita
pelo Claude ou com `git pull https://github.com/jgustavobarbosa/crm_eco.git main` seguido de
`git push`). Os bancos nunca são misturados: cada `git pull` troca só o código.

## Comandos úteis da InnovaIA

```bash
cd /opt/crm-innovaia/deploy/vps
sudo docker compose ps              # situação
sudo docker compose logs -f web     # logs
sudo ./backup.sh                    # backup agora (fica em deploy/vps/backups/)
```
