"""Description facultative sur les paiements

Revision ID: a1b2c3d4e5f6
Revises: f7000d250b57
Create Date: 2026-11-29 18:10:00

"""
from alembic import op
import sqlalchemy as sa


revision = 'a1b2c3d4e5f6'
down_revision = 'f7000d250b57'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('paiement', schema=None) as batch_op:
        batch_op.alter_column('description_id', existing_type=sa.Integer(), nullable=True)


def downgrade():
    # échoue s'il existe des paiements sans description
    with op.batch_alter_table('paiement', schema=None) as batch_op:
        batch_op.alter_column('description_id', existing_type=sa.Integer(), nullable=False)
