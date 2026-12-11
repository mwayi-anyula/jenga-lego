"""booklet cover images, profile pictures, brand for non-LEGO items

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-11 16:45:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('avatar_path', sa.String(length=512), nullable=True))
    with op.batch_alter_table('sets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('brand', sa.String(length=64), nullable=False, server_default='LEGO'))
        batch_op.create_index(batch_op.f('ix_sets_brand'), ['brand'], unique=False)
    with op.batch_alter_table('manuals', schema=None) as batch_op:
        batch_op.add_column(sa.Column('image_path', sa.String(length=512), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('manuals', schema=None) as batch_op:
        batch_op.drop_column('image_path')
    with op.batch_alter_table('sets', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_sets_brand'))
        batch_op.drop_column('brand')
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('avatar_path')
