"""municipio da oportunidade

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-14 13:35:26.626680
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('opportunities', sa.Column('city', sa.String(length=120), nullable=True))


def downgrade():
    op.drop_column('opportunities', 'city')
