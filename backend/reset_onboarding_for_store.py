import sys
sys.path.insert(0, '.')
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

STORE_ID = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'

with Session(engine) as session:
    # Update the store
    result = session.execute(
        text('''UPDATE stores 
                SET status = 'active', 
                    onboarding_complete = false, 
                    onboarding_step = NULL, 
                    uninstalled_at = NULL, 
                    checkout_settings_verified_at = NULL,
                    first_sale_recovered = false,
                    first_sale_celebration_shown = false,
                    first_sale_amount = 0,
                    first_sale_customer_name = 'Customer',
                    first_sale_recovery_time = 'Just now',
                    first_sale_campaign = 'Cart Recovery',
                    first_sale_recovered_at = NULL
                WHERE id = :store_id'''),
        {'store_id': STORE_ID}
    )
    
    session.commit()
    
    print(f"Updated {result.rowcount} row(s)")
    
    # Verify the changes
    result = session.execute(
        text('''SELECT id, domain, status, onboarding_complete, onboarding_step, 
                       checkout_settings_verified_at, uninstalled_at
                FROM stores
                WHERE id = :store_id'''),
        {'store_id': STORE_ID}
    )
    
    row = result.fetchone()
    if row:
        print("\nUpdated store data:")
        print(f"  ID: {row[0]}")
        print(f"  Domain: {row[1]}")
        print(f"  Status: {row[2]}")
        print(f"  Onboarding Complete: {row[3]}")
        print(f"  Onboarding Step: {row[4]}")
        print(f"  Checkout Settings Verified At: {row[5]}")
        print(f"  Uninstalled At: {row[6]}")
