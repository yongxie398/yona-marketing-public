"""migrate timestamp without time zone to timestamp with time zone

Revision ID: 022_migrate_timestamp_types
Revises: 021_insights_covering_indexes
Create Date: 2026-05-19

Converts all `timestamp without time zone` columns to `timestamp with time zone`
to ensure consistent display and comparison across all clients and timezones.

Existing values are interpreted as UTC using `AT TIME ZONE 'UTC'`.
"""
from alembic import op
import sqlalchemy as sa


revision = '022_migrate_timestamp_types'
down_revision = '021_insights_covering_indexes'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        -- email_preferences
        ALTER TABLE email_preferences ALTER COLUMN created_at TYPE timestamp with time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE email_preferences ALTER COLUMN updated_at TYPE timestamp with time zone USING updated_at AT TIME ZONE 'UTC';
        ALTER TABLE email_preferences ALTER COLUMN unsubscribed_at TYPE timestamp with time zone USING unsubscribed_at AT TIME ZONE 'UTC';
        ALTER TABLE email_preferences ALTER COLUMN created_at SET DEFAULT now();
        ALTER TABLE email_preferences ALTER COLUMN updated_at SET DEFAULT now();

        -- unsubscribe_logs
        ALTER TABLE unsubscribe_logs ALTER COLUMN created_at TYPE timestamp with time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE unsubscribe_logs ALTER COLUMN created_at SET DEFAULT now();

        -- cancellation_requests
        ALTER TABLE cancellation_requests ALTER COLUMN created_at TYPE timestamp with time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE cancellation_requests ALTER COLUMN effective_date TYPE timestamp with time zone USING effective_date AT TIME ZONE 'UTC';
        ALTER TABLE cancellation_requests ALTER COLUMN processed_at TYPE timestamp with time zone USING processed_at AT TIME ZONE 'UTC';
        ALTER TABLE cancellation_requests ALTER COLUMN created_at SET DEFAULT now();

        -- refund_requests
        ALTER TABLE refund_requests ALTER COLUMN created_at TYPE timestamp with time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN updated_at TYPE timestamp with time zone USING updated_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN completed_at TYPE timestamp with time zone USING completed_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN processed_at TYPE timestamp with time zone USING processed_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN reviewed_at TYPE timestamp with time zone USING reviewed_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN created_at SET DEFAULT now();
        ALTER TABLE refund_requests ALTER COLUMN updated_at SET DEFAULT now();

        -- refund_policies
        ALTER TABLE refund_policies ALTER COLUMN created_at TYPE timestamp with time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_policies ALTER COLUMN updated_at TYPE timestamp with time zone USING updated_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_policies ALTER COLUMN effective_from TYPE timestamp with time zone USING effective_from AT TIME ZONE 'UTC';
        ALTER TABLE refund_policies ALTER COLUMN effective_to TYPE timestamp with time zone USING effective_to AT TIME ZONE 'UTC';
        ALTER TABLE refund_policies ALTER COLUMN created_at SET DEFAULT now();
        ALTER TABLE refund_policies ALTER COLUMN updated_at SET DEFAULT now();

        -- stores (partial — some columns already with time zone)
        ALTER TABLE stores ALTER COLUMN checkout_settings_verified_at TYPE timestamp with time zone USING checkout_settings_verified_at AT TIME ZONE 'UTC';
        ALTER TABLE stores ALTER COLUMN config_updated_at TYPE timestamp with time zone USING config_updated_at AT TIME ZONE 'UTC';
        ALTER TABLE stores ALTER COLUMN uninstalled_at TYPE timestamp with time zone USING uninstalled_at AT TIME ZONE 'UTC';

        -- tenants (fix inconsistency — skip if column doesn't exist yet)
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'tenants' AND column_name = 'updated_at'
            ) THEN
                ALTER TABLE tenants ALTER COLUMN updated_at TYPE timestamp with time zone USING updated_at AT TIME ZONE 'UTC';
            END IF;
        END $$;
    """)


def downgrade() -> None:
    op.execute("""
        -- email_preferences
        ALTER TABLE email_preferences ALTER COLUMN created_at TYPE timestamp without time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE email_preferences ALTER COLUMN updated_at TYPE timestamp without time zone USING updated_at AT TIME ZONE 'UTC';
        ALTER TABLE email_preferences ALTER COLUMN unsubscribed_at TYPE timestamp without time zone USING unsubscribed_at AT TIME ZONE 'UTC';
        ALTER TABLE email_preferences ALTER COLUMN created_at DROP DEFAULT;
        ALTER TABLE email_preferences ALTER COLUMN updated_at DROP DEFAULT;

        -- unsubscribe_logs
        ALTER TABLE unsubscribe_logs ALTER COLUMN created_at TYPE timestamp without time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE unsubscribe_logs ALTER COLUMN created_at DROP DEFAULT;

        -- cancellation_requests
        ALTER TABLE cancellation_requests ALTER COLUMN created_at TYPE timestamp without time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE cancellation_requests ALTER COLUMN effective_date TYPE timestamp without time zone USING effective_date AT TIME ZONE 'UTC';
        ALTER TABLE cancellation_requests ALTER COLUMN processed_at TYPE timestamp without time zone USING processed_at AT TIME ZONE 'UTC';
        ALTER TABLE cancellation_requests ALTER COLUMN created_at DROP DEFAULT;

        -- refund_requests
        ALTER TABLE refund_requests ALTER COLUMN created_at TYPE timestamp without time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN updated_at TYPE timestamp without time zone USING updated_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN completed_at TYPE timestamp without time zone USING completed_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN processed_at TYPE timestamp without time zone USING processed_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN reviewed_at TYPE timestamp without time zone USING reviewed_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_requests ALTER COLUMN created_at DROP DEFAULT;
        ALTER TABLE refund_requests ALTER COLUMN updated_at DROP DEFAULT;

        -- refund_policies
        ALTER TABLE refund_policies ALTER COLUMN created_at TYPE timestamp without time zone USING created_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_policies ALTER COLUMN updated_at TYPE timestamp without time zone USING updated_at AT TIME ZONE 'UTC';
        ALTER TABLE refund_policies ALTER COLUMN effective_from TYPE timestamp without time zone USING effective_from AT TIME ZONE 'UTC';
        ALTER TABLE refund_policies ALTER COLUMN effective_to TYPE timestamp without time zone USING effective_to AT TIME ZONE 'UTC';
        ALTER TABLE refund_policies ALTER COLUMN created_at DROP DEFAULT;
        ALTER TABLE refund_policies ALTER COLUMN updated_at DROP DEFAULT;

        -- stores
        ALTER TABLE stores ALTER COLUMN checkout_settings_verified_at TYPE timestamp without time zone USING checkout_settings_verified_at AT TIME ZONE 'UTC';
        ALTER TABLE stores ALTER COLUMN config_updated_at TYPE timestamp without time zone USING config_updated_at AT TIME ZONE 'UTC';
        ALTER TABLE stores ALTER COLUMN uninstalled_at TYPE timestamp without time zone USING uninstalled_at AT TIME ZONE 'UTC';

        -- tenants
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'tenants' AND column_name = 'updated_at'
            ) THEN
                ALTER TABLE tenants ALTER COLUMN updated_at TYPE timestamp without time zone USING updated_at AT TIME ZONE 'UTC';
            END IF;
        END $$;
    """)
