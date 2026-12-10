"""per-user interface mode (full | simple)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10 23:45:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('ui_mode', sa.String(length=8), nullable=False, server_default='full'))


def downgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('ui_mode')
