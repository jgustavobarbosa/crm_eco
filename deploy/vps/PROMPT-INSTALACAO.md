# Prompt para instalar o CRM com um assistente de IA na VPS

Use este texto com um assistente que tenha acesso ao terminal da VPS (por exemplo Claude Code
rodando na própria VPS, ou outro agente com acesso SSH). Copie tudo entre as linhas `----`.
Troque o que está entre `< >`.

----
Você vai instalar o CRM ECOIA nesta VPS. A VPS já roda outros serviços em produção (sites,
endereços DuckDNS, tarefas no cron e monitoramento). **Regra principal: não quebre nada que já
funciona.**

Contexto:
- Repositório: https://github.com/jgustavobarbosa/crm_eco (branch main). Se for privado, vou te
  passar um token de leitura quando você pedir.
- Endereço final: https://crm.ecoia360.online
- O DNS fica na Hostinger. O registro A `crm` do domínio `ecoia360.online` já aponta para o IP
  desta VPS (confira com `getent hosts crm.ecoia360.online`). O site www.ecoia360.com.br é outro
  domínio e não deve ser tocado.
- E-mail do administrador do CRM: <SEU E-MAIL>. Nome: <SEU NOME>.
- O repositório tem um instalador pronto: `deploy/vps/install.sh`, e um guia:
  `deploy/vps/GUIA-HOSTINGER.md`. Leia os dois antes de agir.

Regras:
1. Comece só com diagnóstico de leitura: sistema, memória, disco, `docker ps`,
   `ss -tlnp` (quem usa as portas 80, 443 e 8080–8099), qual proxy atende os sites atuais,
   e `crontab -l`. Me mostre um resumo antes de alterar qualquer coisa.
2. Não pare, reinicie, atualize nem remova containers, serviços, pacotes ou arquivos que já
   existem. Não edite configurações de outros sites. Não rode `apt upgrade`,
   `docker system prune`, `docker compose down` fora da pasta do CRM, nem nada com `-v` que apague volumes de outros projetos.
3. Instale o CRM em `/opt/crm-ecoia` (clone o repositório lá) e use o instalador:
   `sudo CRM_DOMAIN=crm.ecoia360.online bash deploy/vps/install.sh`.
   Ele pergunta o e-mail, o nome e a senha do administrador; a senha eu digito no terminal,
   nunca escreva a senha em arquivo nem no chat.
4. Se o proxy atual for Nginx instalado no sistema, o instalador cria só um arquivo novo para
   `crm.ecoia360.online`, testa com `nginx -t` e só recarrega se o teste passar. Se o proxy
   for outro (Nginx Proxy Manager, Traefik, Caddy, Apache), pare e me explique o que vai fazer
   antes de mexer nele, seguindo o GUIA-HOSTINGER.md.
5. Antes de qualquer `reload` de proxy, rode o teste de configuração e me mostre o resultado.
   Nunca use `restart` no proxy; use `reload`.
6. Ao final, confira e me mostre: `docker compose ps` na pasta `deploy/vps`,
   `curl -s http://127.0.0.1:<porta>/healthz`, `curl -sI https://crm.ecoia360.online`,
   e que os sites que já existiam continuam respondendo (teste cada um com `curl -sI`).
7. Se algo der errado, desfaça só o que você criou (a pasta do CRM, o arquivo novo do proxy e
   a linha nova do cron) e me explique o erro.
----

## Sem assistente de IA

Os mesmos passos, manualmente:

```bash
sudo mkdir -p /opt/crm-ecoia && sudo chown "$USER" /opt/crm-ecoia
git clone https://github.com/jgustavobarbosa/crm_eco.git /opt/crm-ecoia
cd /opt/crm-ecoia
sudo CRM_DOMAIN=crm.ecoia360.online bash deploy/vps/install.sh
```
