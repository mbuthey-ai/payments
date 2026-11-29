"""Description facultative sur les ordres permanents

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-11-29 18:25:00

"""
from alembic import op
import sqlalchemy as sa


revision = 'b2c3d4e5f6a7'
down_revision = 'a1b2c3d4e5f6'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('ordre_permanent', schema=None) as batch_op:
        batch_op.alter_column('description_id', existing_type=sa.Integer(), nullable=True)


def downgrade():
    # échoue s'il existe des ordres permanents sans description
    with op.batch_alter_table('ordre_permanent', schema=None) as batch_op:
        batch_op.alter_column('description_id', existing_type=sa.Integer(), nullable=False)
