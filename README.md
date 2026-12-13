# CRM ECOIA

CRM de oportunidades da ECOIA, organizado por **projeto**. O primeiro projeto cadastrado é o
**HemoDigital**, com seu catálogo de oito módulos SaaS independentes (M1 a M8). Outros projetos
da ECOIA podem ser criados pela própria tela, cada um com o seu catálogo.

> O CRM guarda apenas informação comercial e contato institucional. **Não registre dados
> clínicos, de doadores ou de pacientes.**

## O que tem

| Área | O que faz |
|---|---|
| Acesso | Login por e-mail e senha, sessão em cookie `HttpOnly`, proteção CSRF, limite de tentativas de login, troca de senha. Sem cadastro público. |
| Equipe e perfis | `admin` (gerencia equipe, projetos, catálogo e auditoria), `editor` (cria e altera oportunidades, marcos e cobranças) e `viewer` (só consulta). |
| Projetos e módulos | Cada projeto tem seu catálogo. Uma oportunidade só aceita módulos do catálogo do seu projeto. |
| Oportunidades | Estado/UF, órgão, etapa, validação, valor e duração **informados**, probabilidade, vias de contratação, módulos candidatos, responsável, contato, próxima ação, fonte e notas. Filtros, busca e exportação CSV. |
| Marcos e cobranças | Telas com formulário para criar, editar e excluir. Cobrança pode ser ligada a um marco de aceite da mesma oportunidade. |
| Painel | Indicadores e gráficos (valor por estado, etapas, validação, demanda por módulo), filtráveis por projeto. |
| Alertas | Worker cria alertas internos para marcos, cobranças e próximas ações que vencem em até 3 dias ou estão atrasados. |
| WhatsApp | Preparado e **desligado**. Só envia se o administrador configurar a conta oficial e se o colaborador registrar telefone e consentimento no perfil. |
| Auditoria | Toda criação, alteração e exclusão fica registrada com antes/depois. Exclusões são lógicas. |
| Isolamento | Cada consulta é filtrada pelo espaço de trabalho do usuário logado; o navegador nunca escolhe o `tenant_id`. |

### Dados iniciais (HemoDigital)

O bootstrap cadastra o projeto HemoDigital, os módulos M1–M8 e quatro oportunidades com os
valores e durações informados no protótipo:

| UF | Órgão (como informado) | Valor informado | Duração | Etapa no protótipo |
|---|---|---|---|---|
| GO | Goiás (órgão a informar) | R$ 38.000.000,00 | 48 meses | Descoberta |
| DF | Distrito Federal (órgão a informar) | R$ 22.000.000,00 | 24 meses | Qualificação |
| AM | Amazonas (órgão a informar) | R$ 38.000.000,00 | 48 meses | Desenho de solução |
| PA | Hemocentro - Prodepa (a validar) | R$ 38.000.000,00 | 48 meses | Proposta |

Todas ficam com validação **“a validar”**. Vias de contratação vêm marcadas “(a validar)”.
Responsável, contatos, probabilidade e datas ficam **em branco**. A referência da proposta
(R$ 23.226.473,95 para 24 meses, conjunto dos módulos) fica no projeto, sem ser somada às
oportunidades. Revise as etapas: vieram do protótipo de demonstração.

Para não cadastrar nada disso, use `BOOTSTRAP_SEED=false`.

## Tecnologia

Python 3.13 · FastAPI · SQLAlchemy 2 · PostgreSQL · Alembic (revisão inicial em
`migrations/versions/0001_esquema_inicial.py`) · interface em HTML/CSS/JS sem dependências
externas (`static/`) · pytest.

```
app/
  main.py            app FastAPI, cabeçalhos de segurança, /healthz, arquivos estáticos
  config.py          variáveis de ambiente (JWT_SECRET obrigatório)
  db.py, models.py   banco e modelo de dados
  schemas.py         validação de entrada (todo PATCH é tipado e recusa campos extras)
  security.py        sessão, CSRF, perfis, limite de login
  routers/           auth, users, projects, opportunities, tracking (marcos/cobranças), insights
  worker.py          worker de alertas
  notifications.py   canal WhatsApp (desligado sem configuração)
  seed.py            dados iniciais do HemoDigital
  bootstrap.py       cria espaço de trabalho, admin e dados iniciais
migrations/          Alembic
scripts/start.sh     migra, roda o bootstrap (se configurado) e sobe a API
static/              interface
tests/               testes automatizados
render.yaml          Blueprint do Render
```

## Rodar no seu computador

Pré-requisitos: Python 3.13 e PostgreSQL (ou Docker).

```bash
# 1. Banco local (com Docker; ou crie o banco "crm" no seu PostgreSQL)
docker run -d --name crm-pg -e POSTGRES_USER=crm -e POSTGRES_PASSWORD=crm -e POSTGRES_DB=crm -p 5432:5432 postgres:16

# 2. Ambiente Python
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

# 3. Variáveis
cp .env.example .env
# edite .env: cole um JWT_SECRET gerado com
#   python -c "import secrets; print(secrets.token_urlsafe(48))"
# e preencha BOOTSTRAP_EMAIL e BOOTSTRAP_PASSWORD (12+ caracteres)
set -a; source .env; set +a

# 4. Banco, primeiro admin e dados do HemoDigital
alembic upgrade head
python -m app.bootstrap

# 5. Subir
uvicorn app.main:app --reload       # abra http://localhost:8000
python -m app.worker --once         # (opcional) gera alertas uma vez
```

### Testes

```bash
pytest -q                                   # usa SQLite temporário
TEST_DATABASE_URL=postgresql+psycopg://crm:crm@localhost:5432/crm_test pytest -q   # PostgreSQL (recomendado)
```

O banco de teste é criado pelas **migrações Alembic reais** e apagado no fim. Use um banco
separado (`crm_test`), nunca o de produção. O GitHub Actions (`.github/workflows/tests.yml`)
roda tudo em PostgreSQL 16 e em SQLite a cada push e PR.

Os testes cobrem: login, sessão, CSRF, limite de tentativas, troca de senha; isolamento entre
espaços de trabalho em todas as rotas; permissões de admin/editor/viewer; validação de tipos
no PATCH; catálogo por projeto; filtros, CSV e painel; auditoria; worker de alertas (incluindo
datas sem fuso, idempotência, itens excluídos e o modo dentro do site); WhatsApp desligado por padrão e com envio
simulado; bootstrap e dados iniciais; e se a migração bate com os modelos.

---

## Guia de deploy no Render, passo a passo

O Render hospeda a aplicação na internet com HTTPS, sem você administrar servidor. O arquivo
`render.yaml` (Blueprint) já descreve tudo: o site, o worker de alertas e o banco PostgreSQL,
na mesma região (Virgínia, EUA, a mais próxima do Brasil entre as oferecidas).

### Quanto custa (preços do Render em dezembro/2026, em dólar)

| Opção | O que inclui | Custo aproximado |
|---|---|---|
| **Recomendada** | Site `0.5c-512mb` (US$ 7) + worker `0.5c-512mb` (US$ 7) + Postgres `0.1c-256mb` (US$ 6) | **≈ US$ 20/mês** (≈ R$ 110–120) |
| Econômica | Site (US$ 7) + Postgres (US$ 6), com alertas rodando dentro do site (`RUN_ALERTS_IN_WEB=true`) | **≈ US$ 13/mês** (≈ R$ 70–80) |
| Só para testar | Site e Postgres no plano gratuito | US$ 0, mas **o banco gratuito é apagado 30 dias após criado** (mais 14 dias de carência), não tem backup, e o site “dorme” após 15 min sem acesso (leva ~1 min para acordar). **Não use com dados reais.** |

O espaço de trabalho *Hobby* do Render não tem mensalidade; o plano *Pro* (US$ 25/mês) só é
necessário para recursos de equipe no painel do Render, não para os colaboradores usarem o CRM.
Armazenamento extra do Postgres custa US$ 0,30/GB. Câmbio aproximado; confira em
<https://render.com/pricing>.

### Passo 1. Código no GitHub

O código precisa estar no repositório `jgustavobarbosa/crm_eco`, na branch `main` (faça o merge
do PR deste projeto).

### Passo 2. Criar a conta no Render

1. Acesse <https://dashboard.render.com/register> e entre com a sua conta do GitHub.
2. Cadastre um cartão em **Billing** (necessário para os planos pagos).
3. Quando pedir, autorize o Render a ler o repositório `crm_eco`.

### Passo 3. Criar tudo pelo Blueprint

1. No painel, clique em **New +** → **Blueprint**.
2. Escolha o repositório `crm_eco`. O Render lê o `render.yaml` e mostra: `crm-ecoia` (site),
   `crm-ecoia-alertas` (worker), `crm-ecoia-db` (banco) e o grupo `crm-ecoia-whatsapp`.
3. Ele vai pedir os valores marcados para preencher na hora:
   - `BOOTSTRAP_EMAIL`: o seu e-mail (vira o primeiro administrador).
   - `BOOTSTRAP_PASSWORD`: uma senha forte com 12+ caracteres. **Guarde-a.**
   - `BOOTSTRAP_NAME`: seu nome.
4. Clique em **Apply**. O `JWT_SECRET` é gerado sozinho pelo Render, e a URL do banco é ligada
   automaticamente.

**Quer a opção econômica?** Antes do passo 3, apague o bloco do `worker` no `render.yaml` e
troque `RUN_ALERTS_IN_WEB` para `"true"`. **Quer só testar de graça?** Troque os `plan:` para
`free` (sabendo que o banco expira em 30 dias).

### Passo 4. Acompanhar o primeiro deploy

1. Abra o serviço `crm-ecoia` → aba **Logs**. Você deve ver, nesta ordem:
   - `Running upgrade -> 0001, esquema inicial` (tabelas criadas pelo Alembic);
   - `Administrador criado: ...` e `Projeto HemoDigital, módulos M1–M8 ... conferidos`;
   - `Application startup complete`.
2. O Render mostra a URL pública no topo, algo como `https://crm-ecoia.onrender.com`.
3. Abra `https://SUA-URL/healthz`. Deve aparecer `{"status":"ok","database":"ok"}`.
4. No worker `crm-ecoia-alertas` → **Logs**, deve aparecer `Worker de alertas iniciado`.

### Passo 5. Remover a senha de bootstrap

No serviço `crm-ecoia` → **Environment**, apague `BOOTSTRAP_PASSWORD` e salve. O Render
reinicia o site; o administrador continua existindo. (Se esquecer, nada quebra: o bootstrap não
altera um admin que já existe, mas a senha fica guardada à toa.)

### Passo 6. Primeiro acesso e equipe

1. Entre na URL com o e-mail e a senha do bootstrap.
2. Em **Minha conta**, troque a senha.
3. Em **Equipe** → **Novo usuário**, crie cada colaborador com o perfil certo
   (`editor` para quem atualiza o funil, `viewer` para quem só consulta).
4. Envie a URL e a senha inicial a cada pessoa por um canal seguro e peça que troquem a senha
   em **Minha conta**.
5. Revise as oportunidades GO, DF, AM e PA, preenchendo responsáveis e contatos confirmados.

### Passo 7. Segurança e rotina

- **Backups:** o Postgres gratuito não tem backup. Nos planos pagos, confira as opções de
  recuperação e o período coberto em `crm-ecoia-db` → **Recovery**. Faça também uma exportação CSV periódica pela tela.
- **Domínio próprio (opcional):** `crm-ecoia` → **Settings → Custom Domains**, por exemplo
  `crm.ecoia.com.br`; crie o registro CNAME que o Render indicar no seu provedor de DNS.
- **Atualizações:** cada merge na `main` gera novo deploy automático, com as migrações
  aplicadas antes de subir.
- **Trocar o `JWT_SECRET`** (em Environment) derruba todas as sessões; use se suspeitar de vazamento.

### Ligar o WhatsApp (quando quiser)

Fica desligado até tudo abaixo estar pronto:
1. Conta do WhatsApp Business Platform (Meta) verificada, com número cadastrado.
2. Template de mensagem **aprovado** pela Meta, em pt_BR, com um parâmetro no corpo
   (`{{1}}`), que recebe o texto do alerta.
3. No Render → **Environment Groups** → `crm-ecoia-whatsapp`, adicione `WHATSAPP_TOKEN`,
   `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_TEMPLATE_NAME` e mude `WHATSAPP_ENABLED` para `true`.
4. Cada colaborador que quiser receber registra o telefone e marca o consentimento em
   **Minha conta**. Só recebe o responsável pelo marco/oportunidade que deu consentimento.
5. Cada tentativa (enviada ou com falha) fica na tabela `notification_attempts`.

### Alternativas equivalentes ao Render

| Serviço | Como fica | Custo aproximado |
|---|---|---|
| **Railway** | Importa o repositório, adiciona PostgreSQL com um clique. Use `./scripts/start.sh` como comando de start e `python -m app.worker` em um segundo serviço. | Plano Hobby: US$ 5/mês mínimo, com US$ 5 de uso incluído; app pequeno costuma ficar entre US$ 5 e 15. |
| **Fly.io** | Deploy por linha de comando (`fly launch`), Postgres gerenciado à parte. Mais técnico. | Cobra por uso; Postgres gerenciado é o item mais caro. |
| **VPS** (Hetzner, DigitalOcean, Contabo, Magalu Cloud) | Você instala PostgreSQL, Python, Nginx e HTTPS. Mais barato e com opção de servidor no Brasil, mas você cuida de atualização, backup e segurança. | US$ 5–12/mês. |

Qualquer alternativa precisa das mesmas variáveis: `DATABASE_URL`, `JWT_SECRET` (gerado por
você), `APP_ENV=production`, e o comando `./scripts/start.sh`.

---

## Limitações conhecidas

- Sem recuperação de senha por e-mail: o administrador redefine em **Equipe → Editar**.
- O limite de tentativas de login fica na memória do processo; com mais de uma instância web,
  cada uma conta separadamente.
- Alertas são compartilhados pela equipe (marcar como lido vale para todos).
- O envio por WhatsApp foi testado apenas com respostas simuladas da API da Meta, nunca contra
  a API real.
- Não há política automática de retenção/expurgo de dados nem exportação de auditoria.
- Os arquivos do Render (`render.yaml`) seguem a especificação de Blueprint de dezembro/2026,
  mas só são validados de verdade no primeiro deploy.
