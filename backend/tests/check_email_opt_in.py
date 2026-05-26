#!/usr/bin/env python3
"""Check email_opt_in status for customers"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from sqlalchemy import text
from app.db import engine
from sqlalchemy.orm import Session

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"

def check_customers():
    with Session(engine) as session:
        # Get sample customers
        result = session.execute(text('''
            SELECT id, email, first_name, last_name, email_opt_in, sms_opt_in, external_customer_id, created_at
            FROM customers 
            WHERE store_id = :store_id
            ORDER BY created_at DESC
            LIMIT 10
        '''), {"store_id": STORE_ID})
        
        rows = result.fetchall()
        print(f'Sample customers from store {STORE_ID}:')
        print('-' * 100)
        for row in rows:
            print(f'  ID: {row[0]}')
            print(f'  Email: {row[1]}')
            print(f'  Name: {row[2]} {row[3]}')
            print(f'  email_opt_in: {row[4]}')
            print(f'  sms_opt_in: {row[5]}')
            print(f'  external_id: {row[6]}')
            print(f'  created_at: {row[7]}')
            print('-' * 100)
        
        # Count customers by email_opt_in status
        result = session.execute(text('''
            SELECT email_opt_in, COUNT(*) 
            FROM customers 
            WHERE store_id = :store_id
            GROUP BY email_opt_in
        '''), {"store_id": STORE_ID})
        
        print('\nSummary by email_opt_in status:')
        for row in result.fetchall():
            status = row[0] if row[0] is not None else "NULL"
            print(f'  {status}: {row[1]} customers')

if __name__ == "__main__":
    check_customers()
