"""comunicacao e retornos

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14 13:14:09.986639
"""
from alembic import op
import sqlalchemy as sa

# Modelos iniciais da biblioteca de respostas (cópia fixa; não importar do app).
DEFAULT_TEMPLATES = [
    {
        "name": "Pedido de atualização da oportunidade",
        "audience": "colaborador",
        "subject": "[CRM ECOIA] Atualização pedida: {{estado}} / {{orgao}}",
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
        "subject": "[CRM ECOIA] Prazo próximo: {{estado}} / {{orgao}}",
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
            "Atenciosamente,\n{{remetente}}\nECOIA"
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
            "Atenciosamente,\n{{remetente}}\nECOIA"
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
            "Atenciosamente,\n{{remetente}}\nECOIA"
        ),
    },
]


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('message_templates',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('audience', sa.String(length=20), nullable=False),
    sa.Column('subject', sa.String(length=200), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_message_templates_tenant_id'), 'message_templates', ['tenant_id'], unique=False)
    op.create_table('communications',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('opportunity_id', sa.Integer(), nullable=True),
    sa.Column('template_id', sa.Integer(), nullable=True),
    sa.Column('audience', sa.String(length=20), nullable=False),
    sa.Column('recipients', sa.JSON(), nullable=False),
    sa.Column('subject', sa.String(length=200), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('send_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['opportunity_id'], ['opportunities.id'], ),
    sa.ForeignKeyConstraint(['template_id'], ['message_templates.id'], ),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_communications_opportunity_id'), 'communications', ['opportunity_id'], unique=False)
    op.create_index(op.f('ix_communications_send_at'), 'communications', ['send_at'], unique=False)
    op.create_index(op.f('ix_communications_tenant_id'), 'communications', ['tenant_id'], unique=False)
    op.create_table('followups',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('opportunity_id', sa.Integer(), nullable=True),
    sa.Column('assignee_id', sa.Integer(), nullable=False),
    sa.Column('requested_by', sa.Integer(), nullable=True),
    sa.Column('request', sa.Text(), nullable=False),
    sa.Column('due_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('response', sa.Text(), nullable=True),
    sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['assignee_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['opportunity_id'], ['opportunities.id'], ),
    sa.ForeignKeyConstraint(['requested_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_followups_assignee_id'), 'followups', ['assignee_id'], unique=False)
    op.create_index(op.f('ix_followups_opportunity_id'), 'followups', ['opportunity_id'], unique=False)
    op.create_index(op.f('ix_followups_tenant_id'), 'followups', ['tenant_id'], unique=False)
    op.add_column('users', sa.Column('email_alerts', sa.Boolean(), server_default=sa.text('true'), nullable=False))

    # Biblioteca inicial de respostas para cada espaço de trabalho existente
    bind = op.get_bind()
    templates = sa.table(
        "message_templates",
        sa.column("tenant_id", sa.Integer), sa.column("name", sa.String),
        sa.column("audience", sa.String), sa.column("subject", sa.String),
        sa.column("body", sa.Text), sa.column("active", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    now = sa.func.now()
    for (tenant_id,) in bind.execute(sa.text("SELECT id FROM tenants")).all():
        for t in DEFAULT_TEMPLATES:
            bind.execute(templates.insert().values(tenant_id=tenant_id, active=True, created_at=now, **t))


def downgrade():
    op.drop_column('users', 'email_alerts')
    op.drop_index(op.f('ix_followups_tenant_id'), table_name='followups')
    op.drop_index(op.f('ix_followups_opportunity_id'), table_name='followups')
    op.drop_index(op.f('ix_followups_assignee_id'), table_name='followups')
    op.drop_table('followups')
    op.drop_index(op.f('ix_communications_tenant_id'), table_name='communications')
    op.drop_index(op.f('ix_communications_send_at'), table_name='communications')
    op.drop_index(op.f('ix_communications_opportunity_id'), table_name='communications')
    op.drop_table('communications')
    op.drop_index(op.f('ix_message_templates_tenant_id'), table_name='message_templates')
    op.drop_table('message_templates')
    # ### end Alembic commands ###