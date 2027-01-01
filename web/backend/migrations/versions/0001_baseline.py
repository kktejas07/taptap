"""Baseline: the schema as it was when migrations were introduced (version 1.1.0).

Works on an empty database and on one an older version of the API made for itself. Older versions had no
migrations: they created missing tables and added missing columns at start, so a live database can be missing
tables, columns or indexes from later releases. This step fills in whatever is missing and never drops anything.

The tables are written out here, not imported from app.models, so this step stays the same when the models change.
Do not edit it. For a schema change, add a new migration (see "Database changes" in the README).

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

baseline = sa.MetaData()

sa.Table('login_codes', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('used', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_login_codes_email', baseline.tables['login_codes'].c.email, unique=False)

sa.Table('platform_settings', baseline,
    sa.Column('key', sa.String(length=80), nullable=False),
    sa.Column('value', sa.Text(), nullable=False),
    sa.Column('updated_by', sa.String(length=254), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('key')
)

sa.Table('provider_events', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('provider', sa.String(length=20), nullable=False),
    sa.Column('event_id', sa.String(length=160), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('provider', 'event_id', name='uq_provider_event')
)

sa.Table('tenants', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
)

sa.Table('merchants', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('country', sa.String(length=2), nullable=False),
    sa.Column('provider_account_id', sa.String(length=80), nullable=True),
    sa.Column('route_status', sa.String(length=24), nullable=True),
    sa.Column('terminal_location_id', sa.String(length=80), nullable=True),
    sa.Column('pos_device_id', sa.String(length=80), nullable=True),
    sa.Column('pos_store_id', sa.String(length=80), nullable=True),
    sa.Column('kyc_status', sa.String(length=20), nullable=False),
    sa.Column('referral_code', sa.String(length=12), nullable=False),
    sa.Column('referred_by_id', sa.String(length=40), nullable=True),
    sa.Column('business_type', sa.String(length=60), nullable=True),
    sa.Column('address', sa.String(length=300), nullable=True),
    sa.Column('tax_id', sa.String(length=40), nullable=True),
    sa.Column('bank_holder', sa.String(length=120), nullable=True),
    sa.Column('bank_last4', sa.String(length=4), nullable=True),
    sa.Column('bank_code', sa.String(length=20), nullable=True),
    sa.Column('bank_upi', sa.String(length=80), nullable=True),
    sa.Column('bank_status', sa.String(length=20), nullable=True),
    sa.Column('id_review', sa.String(length=20), nullable=True),
    sa.Column('kyc_doc', sa.String(length=12), nullable=True),
    sa.Column('kyc_last4', sa.String(length=4), nullable=True),
    sa.Column('staff_charge_limit_minor', sa.Integer(), nullable=True),
    sa.Column('gst_rate_bps', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('referral_code')
)
sa.Index('ix_merchants_referred_by_id', baseline.tables['merchants'].c.referred_by_id, unique=False)
sa.Index('ix_merchants_tenant_id', baseline.tables['merchants'].c.tenant_id, unique=False)

sa.Table('push_tokens', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('token', sa.String(length=200), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('user_id', sa.String(length=40), nullable=True),
    sa.Column('merchant_id', sa.String(length=40), nullable=True),
    sa.Column('platform', sa.String(length=10), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_push_tokens_merchant_id', baseline.tables['push_tokens'].c.merchant_id, unique=False)
sa.Index('ix_push_tokens_tenant_id', baseline.tables['push_tokens'].c.tenant_id, unique=False)
sa.Index('ix_push_tokens_token', baseline.tables['push_tokens'].c.token, unique=True)
sa.Index('ix_push_tokens_user_id', baseline.tables['push_tokens'].c.user_id, unique=False)

sa.Table('users', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=True),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('pin_hash', sa.String(length=200), nullable=True),
    sa.Column('phone', sa.String(length=20), nullable=True),
    sa.Column('phone_verified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id_review', sa.String(length=12), nullable=True),
    sa.Column('kyc_doc', sa.String(length=12), nullable=True),
    sa.Column('kyc_last4', sa.String(length=4), nullable=True),
    sa.Column('notifications', sa.JSON(), nullable=True),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_users_email', baseline.tables['users'].c.email, unique=True)
sa.Index('ix_users_phone', baseline.tables['users'].c.phone, unique=False)
sa.Index('ix_users_tenant_id', baseline.tables['users'].c.tenant_id, unique=False)

sa.Table('webhook_endpoints', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('url', sa.String(length=500), nullable=False),
    sa.Column('secret', sa.String(length=80), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_webhook_endpoints_tenant_id', baseline.tables['webhook_endpoints'].c.tenant_id, unique=False)

sa.Table('agent_cases', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('merchant_id', sa.String(length=40), nullable=True),
    sa.Column('user_id', sa.String(length=40), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('risk', sa.String(length=10), nullable=False),
    sa.Column('recommendation', sa.String(length=10), nullable=False),
    sa.Column('decider', sa.String(length=20), nullable=False),
    sa.Column('reasons', sa.JSON(), nullable=True),
    sa.Column('evidence', sa.JSON(), nullable=True),
    sa.Column('history', sa.JSON(), nullable=True),
    sa.Column('decided_by', sa.String(length=254), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('note', sa.String(length=300), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_agent_cases_merchant_id', baseline.tables['agent_cases'].c.merchant_id, unique=False)
sa.Index('ix_agent_cases_status', baseline.tables['agent_cases'].c.status, unique=False)
sa.Index('ix_agent_cases_user_id', baseline.tables['agent_cases'].c.user_id, unique=False)

sa.Table('api_keys', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('tenant_id', sa.String(length=40), nullable=False),
    sa.Column('key_hash', sa.String(length=64), nullable=False),
    sa.Column('scope', sa.String(length=20), nullable=False),
    sa.Column('mode', sa.String(length=10), nullable=False),
    sa.Column('merchant_id', sa.String(length=40), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked', sa.Boolean(), nullable=False),
    sa.Column('label', sa.String(length=80), nullable=True),
    sa.Column('user_id', sa.String(length=40), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], ),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_api_keys_key_hash', baseline.tables['api_keys'].c.key_hash, unique=True)
sa.Index('ix_api_keys_tenant_id', baseline.tables['api_keys'].c.tenant_id, unique=False)
sa.Index('ix_api_keys_user_id', baseline.tables['api_keys'].c.user_id, unique=False)

sa.Table('daily_summaries_sent', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('merchant_id', sa.String(length=40), nullable=False),
    sa.Column('day', sa.String(length=10), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('merchant_id', 'day', name='uq_summary_day')
)
sa.Index('ix_daily_summaries_sent_merchant_id', baseline.tables['daily_summaries_sent'].c.merchant_id, unique=False)

sa.Table('join_codes', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('merchant_id', sa.String(length=40), nullable=False),
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_join_codes_code_hash', baseline.tables['join_codes'].c.code_hash, unique=False)
sa.Index('ix_join_codes_merchant_id', baseline.tables['join_codes'].c.merchant_id, unique=False)

sa.Table('pay_codes', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('user_id', sa.String(length=40), nullable=False),
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_pay_codes_code_hash', baseline.tables['pay_codes'].c.code_hash, unique=False)
sa.Index('ix_pay_codes_user_id', baseline.tables['pay_codes'].c.user_id, unique=False)

sa.Table('payments', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('merchant_id', sa.String(length=40), nullable=False),
    sa.Column('amount_minor', sa.Integer(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('method', sa.String(length=20), nullable=False),
    sa.Column('state', sa.String(length=24), nullable=False),
    sa.Column('provider', sa.String(length=20), nullable=False),
    sa.Column('provider_ref', sa.String(length=120), nullable=True),
    sa.Column('client_token', sa.String(length=300), nullable=True),
    sa.Column('transfer_ref', sa.String(length=80), nullable=True),
    sa.Column('transfer_state', sa.String(length=12), nullable=True),
    sa.Column('next_action', sa.JSON(), nullable=True),
    sa.Column('idempotency_key', sa.String(length=80), nullable=False),
    sa.Column('reference', sa.String(length=120), nullable=True),
    sa.Column('failure_reason', sa.String(length=300), nullable=True),
    sa.Column('refunded_minor', sa.Integer(), nullable=False),
    sa.Column('needs_review', sa.Boolean(), nullable=False),
    sa.Column('customer_user_id', sa.String(length=40), nullable=True),
    sa.Column('receipt_token', sa.String(length=40), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('merchant_id', 'idempotency_key', name='uq_payment_idem'),
    sa.UniqueConstraint('receipt_token')
)
sa.Index('ix_payments_customer_user_id', baseline.tables['payments'].c.customer_user_id, unique=False)
sa.Index('ix_payments_merchant_id', baseline.tables['payments'].c.merchant_id, unique=False)
sa.Index('ix_payments_provider_ref', baseline.tables['payments'].c.provider_ref, unique=False)
sa.Index('ix_payments_state', baseline.tables['payments'].c.state, unique=False)

sa.Table('phone_codes', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('user_id', sa.String(length=40), nullable=False),
    sa.Column('phone', sa.String(length=20), nullable=False),
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('used', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_phone_codes_user_id', baseline.tables['phone_codes'].c.user_id, unique=False)

sa.Table('saved_methods', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('user_id', sa.String(length=40), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('label', sa.String(length=60), nullable=False),
    sa.Column('last4', sa.String(length=4), nullable=True),
    sa.Column('upi_id', sa.String(length=100), nullable=True),
    sa.Column('provider_ref', sa.String(length=120), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_saved_methods_user_id', baseline.tables['saved_methods'].c.user_id, unique=False)

sa.Table('webhook_deliveries', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('endpoint_id', sa.String(length=40), nullable=False),
    sa.Column('event_id', sa.String(length=40), nullable=False),
    sa.Column('event_type', sa.String(length=40), nullable=False),
    sa.Column('payload', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_error', sa.String(length=300), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['endpoint_id'], ['webhook_endpoints.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_webhook_deliveries_endpoint_id', baseline.tables['webhook_deliveries'].c.endpoint_id, unique=False)
sa.Index('ix_webhook_deliveries_status', baseline.tables['webhook_deliveries'].c.status, unique=False)

sa.Table('feedback', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('payment_id', sa.String(length=40), nullable=False),
    sa.Column('merchant_id', sa.String(length=40), nullable=False),
    sa.Column('rating', sa.Integer(), nullable=False),
    sa.Column('tags', sa.JSON(), nullable=True),
    sa.Column('note', sa.String(length=280), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], ),
    sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('payment_id')
)
sa.Index('ix_feedback_merchant_id', baseline.tables['feedback'].c.merchant_id, unique=False)

sa.Table('ledger_entries', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('payment_id', sa.String(length=40), nullable=False),
    sa.Column('refund_id', sa.String(length=40), nullable=True),
    sa.Column('account', sa.String(length=40), nullable=False),
    sa.Column('direction', sa.String(length=6), nullable=False),
    sa.Column('amount_minor', sa.Integer(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_ledger_entries_payment_id', baseline.tables['ledger_entries'].c.payment_id, unique=False)

sa.Table('payment_events', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('payment_id', sa.String(length=40), nullable=False),
    sa.Column('type', sa.String(length=40), nullable=False),
    sa.Column('detail', sa.JSON(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_payment_events_payment_id', baseline.tables['payment_events'].c.payment_id, unique=False)

sa.Table('refunds', baseline,
    sa.Column('id', sa.String(length=40), nullable=False),
    sa.Column('payment_id', sa.String(length=40), nullable=False),
    sa.Column('amount_minor', sa.Integer(), nullable=False),
    sa.Column('reason', sa.String(length=200), nullable=True),
    sa.Column('state', sa.String(length=12), nullable=False),
    sa.Column('provider_ref', sa.String(length=120), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], ),
    sa.PrimaryKeyConstraint('id')
)
sa.Index('ix_refunds_payment_id', baseline.tables['refunds'].c.payment_id, unique=False)
sa.Index('ix_refunds_provider_ref', baseline.tables['refunds'].c.provider_ref, unique=False)


def upgrade() -> None:
    conn = op.get_bind()
    already_there = set(sa.inspect(conn).get_table_names())
    baseline.create_all(conn)  # skips tables that exist, and makes the indexes of the ones it creates
    for table in baseline.sorted_tables:
        if table.name in already_there:
            _bring_up_to_date(conn, table)


def _bring_up_to_date(conn, table: sa.Table) -> None:
    live = {c["name"]: c for c in sa.inspect(conn).get_columns(table.name)}
    for col in table.columns:
        if col.name not in live:
            if not col.nullable:  # never happened in any release; there would be no value to give existing rows
                raise RuntimeError(f"{table.name}.{col.name} is missing and cannot be added automatically")
            op.add_column(table.name, sa.Column(col.name, col.type, nullable=True))
        elif col.nullable and not live[col.name]["nullable"] and conn.dialect.name == "postgresql":
            op.alter_column(table.name, col.name, nullable=True)
    have = {i["name"] for i in sa.inspect(conn).get_indexes(table.name)}
    for index in table.indexes:
        if index.name not in have:
            index.create(conn)


def downgrade() -> None:
    raise RuntimeError("The first migration cannot be undone: it would delete every payment")
