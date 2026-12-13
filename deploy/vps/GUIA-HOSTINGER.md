# Guia: CRM em crm.ecoia360.online numa VPS Hostinger que já roda outros serviços

Objetivo: subir o CRM **sem mexer** no que já funciona (sites, DuckDNS, cron, monitoramento).

## Como o CRM fica separado do resto

| Item | Como fica isolado |
|---|---|
| Arquivos | Tudo numa pasta própria (`/opt/crm-ecoia`). |
| Containers | Projeto Docker próprio (`crm-ecoia-db`, `crm-ecoia-web`, `crm-ecoia-worker`), com rede interna própria. |
| Banco | PostgreSQL próprio, em volume próprio, **sem porta aberta** para fora. Não usa nenhum banco existente. |
| Porta | O CRM escuta só em `127.0.0.1:8080` (só o próprio servidor acessa). |
| Memória/CPU | Limites: web 512 MB, worker 256 MB, banco 512 MB, 1 CPU cada. Uso real medido no teste: cerca de 220 MB no total. |
| Logs | Limitados a 30 MB por container (não enchem o disco). |
| Internet | A única mudança compartilhada é **um bloco novo** no proxy (Nginx etc.) para `crm.ecoia360.online`. Os blocos dos outros sites não são tocados. |

Limite honesto: é o mesmo servidor físico. Se a VPS inteira cair, o CRM cai junto; e quem tem
acesso de administrador à VPS também tem acesso ao CRM.

Nas instruções, `IP_DA_VPS` é o IP do seu servidor.

**Atalho:** com o DNS da Parte 1 pronto, você pode trocar as Partes 2 a 6 pelo instalador automático
(veja "Instalação automática" no fim) ou entregar o arquivo `PROMPT-INSTALACAO.md` a um
assistente de IA com acesso ao terminal da VPS.

---

## Parte 1. DNS (já feito)

O endereço do CRM é **crm.ecoia360.online**. O registro já está criado na zona DNS do domínio
`ecoia360.online`:

| Tipo | Nome | TTL | Aponta para |
|---|---|---|---|
| A | crm | 14400 | IP_DA_VPS |

O site `www.ecoia360.com.br` fica em outro domínio e não é afetado por nada deste guia.

Confira no seu computador (pode levar algumas horas para propagar, por causa do TTL de 4 h):
```bash
nslookup crm.ecoia360.online       # deve responder com o IP_DA_VPS
```

Use o endereço **sem www**: `https://crm.ecoia360.online`. Um `www.crm...` exigiria outro
registro e outro certificado, sem ganho nenhum.

Observação: o menu **"Subdomínios"** do hPanel cria uma pasta na hospedagem de sites, não aponta
para a VPS. Para o CRM, vale só o **registro A** acima.

---

## Parte 2. Diagnóstico da VPS (só leitura, não altera nada)

Entre no terminal da VPS por um destes caminhos:
- **Terminal do navegador:** hPanel → **VPS** → seu servidor → botão **Terminal do navegador**.
  Não depende da porta 22 e já entra como root.
- **SSH:** use o comando que aparece em hPanel → **VPS** → **Visão geral** (por exemplo
  `ssh root@IP_DA_VPS`, ou `ssh -p PORTA root@IP_DA_VPS` se a porta for outra).

Se o SSH responder **"Connection refused"**: a porta está errada, ou o firewall da VPS
(hPanel → VPS → **Segurança → Firewall**) não libera a porta do SSH, ou esse IP é da hospedagem
de sites e não da VPS (na hospedagem o SSH é na porta 65002 com usuário `u123...`, e ela **não
roda Docker**). Enquanto isso, use o Terminal do navegador.

Depois de entrar, rode:

```bash
docker --version && docker compose version      # 1) Docker instalado?
sudo ss -tlnp | grep -E ':(80|443|8080) '        # 2) Quem usa as portas 80, 443 e 8080?
docker ps --format '{{.Names}}  {{.Image}}  {{.Ports}}'   # 3) Containers rodando
free -h && df -h /                               # 4) Memória e disco livres
```

Como ler o resultado do comando 2:
- Aparece `nginx` → **Caso A** (Nginx instalado direto no sistema).
- Aparece `docker-proxy` nas portas 80/443 → o proxy roda em container. Veja no comando 3
  qual é: `jc21/nginx-proxy-manager` → **Caso B**; `traefik` → **Caso C**; `caddy` → **Caso C**.
- Aparece `apache2`/`httpd` → **Caso D**.
- Se `:8080` já estiver em uso, escolha outra porta livre (por exemplo 8095) e use-a como
  `CRM_PORT` no passo 4.

Precisa de pelo menos ~700 MB de memória livre e 2 GB de disco.

Se o Docker não estiver instalado: `curl -fsSL https://get.docker.com | sh`. Isso só adiciona o
Docker; não mexe em Nginx, cron ou outros serviços.

---

## Parte 3. Instalar o CRM

```bash
sudo mkdir -p /opt/crm-ecoia && sudo chown $USER /opt/crm-ecoia
git clone https://github.com/jgustavobarbosa/crm_eco.git /opt/crm-ecoia
cd /opt/crm-ecoia/deploy/vps
cp .env.example .env
```

Repositório privado? O `git clone` vai pedir usuário e um **token** do GitHub (Settings →
Developer settings → Personal access tokens → *Fine-grained*, com permissão de leitura só no
`crm_eco`).

### Passo 4. Preencher o `.env`

Gere duas senhas aleatórias (rode duas vezes):
```bash
openssl rand -base64 36 | tr -d '/+=' | cut -c1-40
```
Edite com `nano .env` e preencha:
```
POSTGRES_PASSWORD=<primeira senha gerada>
JWT_SECRET=<segunda senha gerada>
COOKIE_SECURE=true
CRM_DOMAIN=crm.ecoia360.online
CRM_PORT=8080            # ou a porta livre que você escolheu na Parte 2
BOOTSTRAP_EMAIL=<seu e-mail>
BOOTSTRAP_PASSWORD=<senha forte com 12+ caracteres, para o seu primeiro login>
BOOTSTRAP_NAME=Gustavo
```
Deixe os campos de DuckDNS em branco (não são usados aqui). Salve (`Ctrl+O`, `Enter`, `Ctrl+X`).

```bash
chmod 600 .env            # só o seu usuário lê o arquivo de senhas
```

### Passo 5. Subir

```bash
docker compose up -d --build
docker compose ps                     # db, web e worker "Up"; web "(healthy)" em ~30 s
docker compose logs web | tail -20    # procure "Administrador criado" e "Application startup complete"
curl http://127.0.0.1:8080/healthz    # {"status":"ok","database":"ok"}
```

Até aqui nada ficou público e nada dos outros serviços foi tocado.

---

## Parte 4. Publicar em https://crm.ecoia360.online

Faça **só o caso** que a Parte 2 indicou.

### Caso A: Nginx instalado no sistema

```bash
sudo cp /opt/crm-ecoia/deploy/vps/nginx-crm.conf /etc/nginx/sites-available/crm-ecoia
sudo sed -i 's/crm-ecoia.duckdns.org/crm.ecoia360.online/' /etc/nginx/sites-available/crm-ecoia
# se mudou a porta: sudo sed -i 's/127.0.0.1:8080/127.0.0.1:8095/' /etc/nginx/sites-available/crm-ecoia
sudo ln -s /etc/nginx/sites-available/crm-ecoia /etc/nginx/sites-enabled/crm-ecoia
sudo nginx -t                  # TEM que dizer "syntax is ok" e "test is successful"
sudo systemctl reload nginx    # reload não derruba os outros sites
sudo certbot --nginx -d crm.ecoia360.online     # HTTPS grátis (Let's Encrypt)
```
Se o seu Nginx usa `/etc/nginx/conf.d/` em vez de `sites-available`, copie o arquivo para
`/etc/nginx/conf.d/crm-ecoia.conf` e pule o `ln -s`. Se `nginx -t` der erro, **não** faça o
reload: apague o arquivo novo e me mande a mensagem de erro.
Sem certbot: `sudo apt install certbot python3-certbot-nginx`.

### Caso B: Nginx Proxy Manager (em Docker)

1. Descubra a rede do NPM: `docker inspect <nome-do-container-npm> --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}'`.
2. No `.env` do CRM, preencha `PROXY_NETWORK=<essa rede>` e suba assim:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.proxy-net.yml up -d
   ```
3. No painel do NPM (geralmente `http://IP_DA_VPS:81`) → **Proxy Hosts** → **Add Proxy Host**:
   - Domain: `crm.ecoia360.online` · Scheme: `http` · Forward Hostname: `crm-ecoia-web-1` · Port: `8000`
   - Marque **Block Common Exploits**.
   - Aba **SSL** → *Request a new SSL Certificate* → marque **Force SSL** → Save.

### Caso C: Traefik ou Caddy em Docker

Use o mesmo passo 1–2 do Caso B (rede compartilhada). Depois:
- **Caddy:** adicione ao Caddyfile dele
  `crm.ecoia360.online { reverse_proxy crm-ecoia-web-1:8000 }` e recarregue o Caddy.
- **Traefik:** me mande como ele está configurado (labels ou arquivo), que eu escrevo as linhas.

### Caso D: Apache

Me avise; o bloco é parecido com o do Nginx (`ProxyPass / http://127.0.0.1:8080/`) e o HTTPS
sai com `sudo certbot --apache -d crm.ecoia360.online`.

**Não use** o perfil `caddy` do `docker-compose.yml` nessa VPS: ele tenta ocupar as portas 80 e
443, que já são dos seus outros sites.

Teste: abra `https://crm.ecoia360.online` e entre com o e-mail e a senha do bootstrap.

---

## Parte 5. Depois do primeiro login

```bash
cd /opt/crm-ecoia/deploy/vps
nano .env                    # apague só o valor de BOOTSTRAP_PASSWORD
docker compose up -d         # (Caso B/C: use os dois -f, como na subida)
```
No CRM: **Minha conta** → troque a senha. **Equipe** → crie os colaboradores
(`editor` atualiza o funil; `viewer` só consulta).

## Parte 6. Backup diário (junto ao seu cron atual)

```bash
/opt/crm-ecoia/deploy/vps/backup.sh          # testa agora
crontab -e                                    # ADICIONE no fim, sem apagar as linhas que já existem:
0 3 * * * /opt/crm-ecoia/deploy/vps/backup.sh >> /opt/crm-ecoia/backup.log 2>&1
```
Ficam 14 dias em `/opt/crm-ecoia/deploy/vps/backups/`. De vez em quando, copie para fora da
VPS (por exemplo `scp` para o seu computador).

## Parte 7. Monitoramento (opcional)

Se o seu monitoramento aceita checagem HTTP, aponte para `https://crm.ecoia360.online/healthz`.
Responde `200` com `{"status":"ok","database":"ok"}`, ou `503` se o banco cair.

## Atualizar para uma versão nova

```bash
cd /opt/crm-ecoia && git pull && cd deploy/vps && docker compose up -d --build
```

## Desfazer tudo (sem afetar o resto)

```bash
cd /opt/crm-ecoia/deploy/vps
docker compose down -v           # remove containers E o banco do CRM (apaga os dados do CRM!)
sudo rm /etc/nginx/sites-enabled/crm-ecoia /etc/nginx/sites-available/crm-ecoia && sudo nginx -t && sudo systemctl reload nginx   # Caso A
crontab -e                       # remova a linha do backup.sh
sudo rm -rf /opt/crm-ecoia
```
E apague o registro DNS `crm` no hPanel.

---

## Instalação automática

Depois de criar o registro DNS (Parte 1), na VPS:

```bash
sudo mkdir -p /opt/crm-ecoia && sudo chown "$USER" /opt/crm-ecoia
git clone https://github.com/jgustavobarbosa/crm_eco.git /opt/crm-ecoia
cd /opt/crm-ecoia
sudo CRM_DOMAIN=crm.ecoia360.online bash deploy/vps/install.sh
```

O instalador:
1. faz o diagnóstico (Docker, proxy nas portas 80/443, memória, disco) sem alterar nada;
2. pergunta seu e-mail, nome e senha de administrador (a senha não aparece na tela);
3. escolhe uma porta interna livre entre 8080 e 8099 e gera senhas aleatórias para o banco e a sessão;
4. sobe os containers e espera o CRM responder;
5. apaga a senha inicial do `.env` depois de criar o administrador;
6. confere se `crm.ecoia360.online` já aponta para a VPS;
7. **se o proxy for Nginx do sistema:** cria só um arquivo novo, roda `nginx -t` e só recarrega
   se o teste passar (se falhar, apaga o arquivo novo); emite o HTTPS com certbot quando o DNS
   estiver certo. **Outros proxies:** mostra o que configurar, sem mexer;
8. agenda o backup diário no cron, sem apagar linhas existentes, e faz o primeiro backup.

Pode rodar de novo quantas vezes quiser (por exemplo, depois que o DNS propagar, para emitir o
HTTPS): ele reaproveita a configuração e não duplica nada. O registro de tudo fica em
`/opt/crm-ecoia/install.log`.
