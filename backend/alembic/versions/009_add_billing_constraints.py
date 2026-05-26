"""Add constraints to billing tables

Revision ID: 009
Revises: 008
Create Date: 2026-04-08 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision: str = '009'
down_revision: Union[str, None] = '008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add constraints to billing tables."""
    
    # Check if store_billing_quotas table exists before adding constraints
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'store_billing_quotas') THEN
                -- Add unique constraint to store_billing_quotas (one quota per store)
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'uq_store_billing_quotas_store_id') THEN
                    ALTER TABLE store_billing_quotas 
                    ADD CONSTRAINT uq_store_billing_quotas_store_id 
                    UNIQUE (store_id);
                END IF;
                
                -- Add check constraints for non-negative values
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_quota_monthly_budget_positive') THEN
                    ALTER TABLE store_billing_quotas 
                    ADD CONSTRAINT chk_quota_monthly_budget_positive 
                    CHECK (monthly_budget >= 0);
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_quota_spent_non_negative') THEN
                    ALTER TABLE store_billing_quotas 
                    ADD CONSTRAINT chk_quota_spent_non_negative 
                    CHECK (current_monthly_spent >= 0);
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_quota_recovered_non_negative') THEN
                    ALTER TABLE store_billing_quotas 
                    ADD CONSTRAINT chk_quota_recovered_non_negative 
                    CHECK (current_monthly_recovered >= 0);
                END IF;
            END IF;
        END $$;
    """)
    
    # Check if store_billing_summaries table exists before adding constraints
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'store_billing_summaries') THEN
                -- Add unique constraint to store_billing_summaries
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'uq_store_billing_summaries_store_period') THEN
                    ALTER TABLE store_billing_summaries 
                    ADD CONSTRAINT uq_store_billing_summaries_store_period 
                    UNIQUE (store_id, billing_period_start);
                END IF;
                
                -- Add check constraints for non-negative values
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_summary_recovered_non_negative') THEN
                    ALTER TABLE store_billing_summaries 
                    ADD CONSTRAINT chk_summary_recovered_non_negative 
                    CHECK (total_recovered_revenue >= 0);
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_summary_free_tier_non_negative') THEN
                    ALTER TABLE store_billing_summaries 
                    ADD CONSTRAINT chk_summary_free_tier_non_negative 
                    CHECK (free_tier_remaining >= 0);
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_summary_billable_non_negative') THEN
                    ALTER TABLE store_billing_summaries 
                    ADD CONSTRAINT chk_summary_billable_non_negative 
                    CHECK (billable_revenue >= 0);
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_summary_fee_non_negative') THEN
                    ALTER TABLE store_billing_summaries 
                    ADD CONSTRAINT chk_summary_fee_non_negative 
                    CHECK (calculated_fee >= 0);
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_summary_ai_cost_non_negative') THEN
                    ALTER TABLE store_billing_summaries 
                    ADD CONSTRAINT chk_summary_ai_cost_non_negative 
                    CHECK (ai_cost_incurred >= 0);
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_summary_messages_non_negative') THEN
                    ALTER TABLE store_billing_summaries 
                    ADD CONSTRAINT chk_summary_messages_non_negative 
                    CHECK (ai_messages_sent >= 0);
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM pg_constraint 
                               WHERE conname = 'chk_summary_emails_non_negative') THEN
                    ALTER TABLE store_billing_summaries 
                    ADD CONSTRAINT chk_summary_emails_non_negative 
                    CHECK (emails_sent >= 0);
                END IF;
            END IF;
        END $$;
    """)
    
    # Add indexes for better query performance (use IF NOT EXISTS)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'store_billing_quotas') THEN
                CREATE INDEX IF NOT EXISTS idx_store_billing_quotas_store_id 
                ON store_billing_quotas (store_id);
            END IF;
            
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'store_billing_quotas') THEN
                CREATE INDEX IF NOT EXISTS idx_store_billing_quotas_reset_date 
                ON store_billing_quotas (reset_date);
            END IF;
            
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'store_billing_summaries') THEN
                CREATE INDEX IF NOT EXISTS idx_store_billing_summaries_store_id 
                ON store_billing_summaries (store_id);
            END IF;
            
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'store_billing_summaries') THEN
                CREATE INDEX IF NOT EXISTS idx_store_billing_summaries_period 
                ON store_billing_summaries (billing_period_start, billing_period_end);
            END IF;
            
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'store_billing_summaries') THEN
                CREATE INDEX IF NOT EXISTS idx_store_billing_summaries_status 
                ON store_billing_summaries (store_id, billing_period_start, status);
            END IF;
        END $$;
    """)


def downgrade() -> None:
    """Remove constraints from billing tables."""
    
    # Drop indexes
    op.execute("DROP INDEX IF EXISTS idx_store_billing_summaries_status")
    op.execute("DROP INDEX IF EXISTS idx_store_billing_summaries_period")
    op.execute("DROP INDEX IF EXISTS idx_store_billing_summaries_store_id")
    op.execute("DROP INDEX IF EXISTS idx_store_billing_quotas_reset_date")
    op.execute("DROP INDEX IF EXISTS idx_store_billing_quotas_store_id")
    
    # Drop check constraints from store_billing_summaries
    op.execute("ALTER TABLE store_billing_summaries DROP CONSTRAINT IF EXISTS chk_summary_emails_non_negative")
    op.execute("ALTER TABLE store_billing_summaries DROP CONSTRAINT IF EXISTS chk_summary_messages_non_negative")
    op.execute("ALTER TABLE store_billing_summaries DROP CONSTRAINT IF EXISTS chk_summary_ai_cost_non_negative")
    op.execute("ALTER TABLE store_billing_summaries DROP CONSTRAINT IF EXISTS chk_summary_fee_non_negative")
    op.execute("ALTER TABLE store_billing_summaries DROP CONSTRAINT IF EXISTS chk_summary_billable_non_negative")
    op.execute("ALTER TABLE store_billing_summaries DROP CONSTRAINT IF EXISTS chk_summary_free_tier_non_negative")
    op.execute("ALTER TABLE store_billing_summaries DROP CONSTRAINT IF EXISTS chk_summary_recovered_non_negative")
    
    # Drop check constraints from store_billing_quotas
    op.execute("ALTER TABLE store_billing_quotas DROP CONSTRAINT IF EXISTS chk_quota_recovered_non_negative")
    op.execute("ALTER TABLE store_billing_quotas DROP CONSTRAINT IF EXISTS chk_quota_spent_non_negative")
    op.execute("ALTER TABLE store_billing_quotas DROP CONSTRAINT IF EXISTS chk_quota_monthly_budget_positive")
    
    # Drop unique constraints
    op.execute("ALTER TABLE store_billing_summaries DROP CONSTRAINT IF EXISTS uq_store_billing_summaries_store_period")
    op.execute("ALTER TABLE store_billing_quotas DROP CONSTRAINT IF EXISTS uq_store_billing_quotas_store_id")
