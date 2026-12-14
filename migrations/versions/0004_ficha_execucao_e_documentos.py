"""ficha execucao e documentos

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-14 14:05:30.039658
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('account_entries',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('opportunity_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('category', sa.String(length=80), nullable=True),
    sa.Column('description', sa.String(length=300), nullable=False),
    sa.Column('amount', sa.Numeric(precision=16, scale=2), nullable=False),
    sa.Column('entry_date', sa.DateTime(timezone=True), nullable=False),
    sa.Column('document_url', sa.String(length=1000), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['opportunity_id'], ['opportunities.id'], ),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_account_entries_opportunity_id'), 'account_entries', ['opportunity_id'], unique=False)
    op.create_index(op.f('ix_account_entries_tenant_id'), 'account_entries', ['tenant_id'], unique=False)
    op.create_table('document_links',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('project_id', sa.Integer(), nullable=True),
    sa.Column('opportunity_id', sa.Integer(), nullable=True),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('url', sa.String(length=1000), nullable=False),
    sa.Column('category', sa.String(length=40), nullable=False),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['opportunity_id'], ['opportunities.id'], ),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_document_links_opportunity_id'), 'document_links', ['opportunity_id'], unique=False)
    op.create_index(op.f('ix_document_links_project_id'), 'document_links', ['project_id'], unique=False)
    op.create_index(op.f('ix_document_links_tenant_id'), 'document_links', ['tenant_id'], unique=False)
    op.add_column('opportunities', sa.Column('description', sa.Text(), nullable=True))
    op.add_column('opportunities', sa.Column('prospecting', sa.Text(), nullable=True))
    op.add_column('opportunities', sa.Column('drive_url', sa.String(length=1000), nullable=True))
    op.add_column('opportunities', sa.Column('progress', sa.Integer(), nullable=True))
    op.add_column('projects', sa.Column('drive_url', sa.String(length=1000), nullable=True))


def downgrade():
    op.drop_column('projects', 'drive_url')
    op.drop_column('opportunities', 'progress')
    op.drop_column('opportunities', 'drive_url')
    op.drop_column('opportunities', 'prospecting')
    op.drop_column('opportunities', 'description')
    op.drop_index(op.f('ix_document_links_tenant_id'), table_name='document_links')
    op.drop_index(op.f('ix_document_links_project_id'), table_name='document_links')
    op.drop_index(op.f('ix_document_links_opportunity_id'), table_name='document_links')
    op.drop_table('document_links')
    op.drop_index(op.f('ix_account_entries_tenant_id'), table_name='account_entries')
    op.drop_index(op.f('ix_account_entries_opportunity_id'), table_name='account_entries')
    op.drop_table('account_entries')
