"""Dados iniciais do projeto HemoDigital.

Origem: protótipo "HemoDigital CRM de Oportunidades" e conversa com a IA anterior.
Valores e durações foram informados pelo usuário e NÃO estão validados. Órgãos, vias jurídicas,
responsáveis, contatos e datas não confirmados ficam "a validar" ou em branco. Nada foi inventado.
"""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MessageTemplate, Opportunity, Project, ProjectModule

HEMODIGITAL = {
    "name": "HemoDigital",
    "description": (
        "Portfólio de oito sistemas SaaS independentes para hemorrede (M1 a M8). Contratar um "
        "módulo não exige os demais; integrações por API são opcionais e registradas no escopo "
        "de cada oportunidade. O CRM não armazena dados clínicos, de doadores ou de pacientes."
    ),
    "reference_value": Decimal("23226473.95"),
    "reference_note": (
        "Referência da proposta em PDF: 24 meses, conjunto dos módulos. Não reconciliada com os "
        "valores e durações das oportunidades."
    ),
}

HEMODIGITAL_MODULES = [
    ("M1", "Regulação Regional dos Estoques", "Saldos, validade e alertas por unidade.", "Cadastro de unidades e estoques"),
    ("M2", "Intercambiamento Inteligente", "Oferta e transferência entre unidades, com autorização humana.", "M1 recomendado"),
    ("M3", "Dashboard e Governança de Dados", "Indicadores, qualidade de dados e trilha de auditoria.", "Fontes de dados mapeadas"),
    ("M4", "Banco Regional de Vidas Salvas", "Desfechos transfusionais com método explícito; sem afirmar causalidade sem método válido.", "Protocolo metodológico definido"),
    ("M5", "Portal do Doador e Educomunicação", "Informações, preferências e agenda do doador.", "Consentimento do doador"),
    ("M6", "Gestão da Coleta e Busca Ativa", "Planejamento e campanhas autorizadas, com revisão humana.", "Calendário de coleta"),
    ("M7", "Rastreabilidade e Itinerário do Paciente", "Etapas, pendências e acompanhamento.", "Integração com triagem"),
    ("M8", "Integração Hospitalar e Estoque", "Requisições, recebimento e saldo hospitalar.", "Cadastro hospitalar"),
]

_COMMON = {
    "validation_status": "a validar",
    "source": "Informado pelo usuário",
    "modules": [],
    "owner_id": None,
    "contact_name": None,
    "contact_email": None,
    "contact_phone": None,
    "next_action_at": None,
    "probability": None,
}

HEMODIGITAL_OPPORTUNITIES = [
    {
        "state": "GO", "name": "Goiás (órgão a informar)", "stage": "Descoberta",
        "amount": Decimal("38000000"), "duration_months": 48,
        "contract_paths": ["OS (a validar)", "OSC (a validar)", "Projeto de P&D (a validar)"],
        "next_action": "Confirmar órgão e modalidade",
        "notes": "Valor e duração informados pelo usuário, não validados.",
    },
    {
        "state": "DF", "name": "Distrito Federal (órgão a informar)", "stage": "Qualificação",
        "amount": Decimal("22000000"), "duration_months": 24,
        "contract_paths": ["ICT/fundação em P&D (a validar)", "Contratação com empresa pública (a validar)"],
        "next_action": "Validar caminho ICT/fundação",
        "notes": "Valor e duração informados pelo usuário, não validados.",
    },
    {
        "state": "AM", "name": "Amazonas (órgão a informar)", "stage": "Desenho de solução",
        "amount": Decimal("38000000"), "duration_months": 48,
        "contract_paths": ["OS (a validar)", "OSC (a validar)", "Projeto de P&D (a validar)"],
        "next_action": "Levantar escopo",
        "notes": "Valor e duração informados pelo usuário, não validados.",
    },
    {
        "state": "PA", "name": "Hemocentro - Prodepa (a validar)", "stage": "Proposta",
        "amount": Decimal("38000000"), "duration_months": 48,
        "contract_paths": ["Entidade/parceiro pretendido (a validar)"],
        "next_action": "Confirmar relação institucional",
        "notes": (
            "Entidade pretendida, sem presunção de relação institucional nem instrumento aprovado. "
            "Valor e duração informados pelo usuário, não validados."
        ),
    },
]


def seed_hemodigital(db: Session, tenant_id: int) -> Project:
    """Cria o projeto HemoDigital, o catálogo M1–M8 e as 4 oportunidades. Idempotente."""
    project = db.scalar(select(Project).where(
        Project.tenant_id == tenant_id, Project.name == HEMODIGITAL["name"],
    ))
    if project is None:
        project = Project(tenant_id=tenant_id, **HEMODIGITAL)
        db.add(project)
        db.flush()

    existing = set(db.scalars(select(ProjectModule.code).where(ProjectModule.project_id == project.id)))
    for pos, (code, name, summary, pre) in enumerate(HEMODIGITAL_MODULES, start=1):
        if code not in existing:
            db.add(ProjectModule(
                tenant_id=tenant_id, project_id=project.id, code=code, name=name,
                summary=summary, prerequisite=pre, position=pos,
            ))

    have = {
        (o.state, o.name) for o in db.scalars(select(Opportunity).where(
            Opportunity.tenant_id == tenant_id, Opportunity.project_id == project.id,
        ))
    }
    for item in HEMODIGITAL_OPPORTUNITIES:
        if (item["state"], item["name"]) not in have:
            db.add(Opportunity(tenant_id=tenant_id, project_id=project.id, **(_COMMON | item)))
    db.flush()
    return project


DEFAULT_TEMPLATES = [
    {
        "name": "Pedido de atualização da oportunidade",
        "audience": "colaborador",
        "subject": "[CRM {{empresa}}] Atualização pedida: {{estado}} / {{orgao}}",
        "body": (
            "Olá, {{responsavel}}.\n\n"
            "Pode atualizar no CRM a situação da oportunidade {{estado}} / {{orgao}} (projeto {{projeto}})?\n"
            "Etapa atual: {{etapa}}.\n"
            "Próxima ação registrada: {{proxima_acao}} (data: {{data_proxima_acao}}).\n\n"
            "Se algum prazo ainda não estiver definido, registre a data prevista ou marque como \"a validar\".\n\n"
            "Obrigado,\n{{remetente}}"
        ),
    },
    {
        "name": "Lembrete de prazo",
        "audience": "colaborador",
        "subject": "[CRM {{empresa}}] Prazo próximo: {{estado}} / {{orgao}}",
        "body": (
            "Olá, {{responsavel}}.\n\n"
            "Lembrete da oportunidade {{estado}} / {{orgao}}.\n"
            "Próxima ação: {{proxima_acao}}.\n"
            "Data prevista: {{data_proxima_acao}}.\n\n"
            "Se o prazo mudou, atualize no CRM.\n\n{{remetente}}"
        ),
    },
    {
        "name": "Acompanhamento após contato",
        "audience": "cliente",
        "subject": "{{projeto}}: acompanhamento",
        "body": (
            "Prezado(a) {{contato}},\n\n"
            "Agradecemos o contato sobre o {{projeto}}. Seguimos à disposição para os próximos passos "
            "e para esclarecer qualquer dúvida.\n\n"
            "Atenciosamente,\n{{remetente}}\n{{empresa}}"
        ),
    },
    {
        "name": "Solicitação de documentos",
        "audience": "cliente",
        "subject": "{{projeto}}: documentos para continuidade",
        "body": (
            "Prezado(a) {{contato}},\n\n"
            "Para darmos continuidade ao {{projeto}}, poderia nos indicar os documentos e o rito "
            "aplicáveis no seu órgão? Assim alinhamos o cronograma com a sua equipe.\n\n"
            "Atenciosamente,\n{{remetente}}\n{{empresa}}"
        ),
    },
    {
        "name": "Confirmação de reunião",
        "audience": "cliente",
        "subject": "{{projeto}}: confirmação de reunião",
        "body": (
            "Prezado(a) {{contato}},\n\n"
            "Gostaríamos de confirmar a reunião sobre o {{projeto}}. Por favor, nos informe a melhor "
            "data e horário para a sua equipe.\n\n"
            "Atenciosamente,\n{{remetente}}\n{{empresa}}"
        ),
    },
]


def seed_templates(db: Session, tenant_id: int) -> None:
    """Cria a biblioteca inicial de respostas, se o espaço ainda não tiver nenhum modelo."""
    if db.scalar(select(MessageTemplate.id).where(MessageTemplate.tenant_id == tenant_id).limit(1)):
        return
    for t in DEFAULT_TEMPLATES:
        db.add(MessageTemplate(tenant_id=tenant_id, **t))
    db.flush()
