"""Refund retries, provider payment ids (disputes), and which sign-in a push token belongs to

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('payments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('provider_payment_ref', sa.String(length=120), nullable=True))
        batch_op.create_index(batch_op.f('ix_payments_provider_payment_ref'), ['provider_payment_ref'], unique=False)

    with op.batch_alter_table('push_tokens', schema=None) as batch_op:
        batch_op.add_column(sa.Column('key_id', sa.String(length=40), nullable=True))
        batch_op.create_index(batch_op.f('ix_push_tokens_key_id'), ['key_id'], unique=False)

    with op.batch_alter_table('refunds', schema=None) as batch_op:
        batch_op.add_column(sa.Column('idempotency_key', sa.String(length=80), nullable=True))
        batch_op.create_index('uq_refund_idem', ['payment_id', 'idempotency_key'], unique=True)



def downgrade() -> None:
    with op.batch_alter_table('refunds', schema=None) as batch_op:
        batch_op.drop_index('uq_refund_idem')
        batch_op.drop_column('idempotency_key')

    with op.batch_alter_table('push_tokens', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_push_tokens_key_id'))
        batch_op.drop_column('key_id')

    with op.batch_alter_table('payments', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_payments_provider_payment_ref'))
        batch_op.drop_column('provider_payment_ref')

