import os
from dotenv import load_dotenv
from urllib.parse import urlparse
import psycopg2
from pathlib import Path

# Load environment variables
load_dotenv()

# Get local database URL
local_db_url = os.getenv('DATABASE_URL', 'postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing')

# Connect to the local database
try:
    parsed_url = urlparse(local_db_url)
    conn_params = {
        'host': parsed_url.hostname,
        'database': parsed_url.path[1:],  # Remove leading '/'
        'user': parsed_url.username,
        'password': parsed_url.password,
        'port': parsed_url.port
    }

    conn = psycopg2.connect(**conn_params)
    cursor = conn.cursor()
    
    # Get all tables
    cursor.execute('''
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public' 
        ORDER BY table_name
    ''')
    
    tables = cursor.fetchall()
    
    # Generate complete schema
    schema_sql = '''-- Schema Generated from Local Database Instance
-- Based on actual tables in the local PostgreSQL database
-- This reflects the real schema as of February 2026

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

'''
    
    # For each table, get its structure
    for table_row in tables:
        table_name = table_row[0]
        
        # Get table columns
        cursor.execute('''
            SELECT 
                column_name, 
                data_type, 
                is_nullable, 
                column_default
            FROM information_schema.columns 
            WHERE table_name = %s
            ORDER BY ordinal_position
        ''', (table_name,))
        
        columns = cursor.fetchall()
        
        schema_sql += f'-- {table_name} table\n'
        schema_sql += f'CREATE TABLE IF NOT EXISTS {table_name} (\n'
        
        for i, col in enumerate(columns):
            col_name, col_type, nullable, default_val = col
            col_def = f'    {col_name} {col_type}'
            
            if nullable == 'NO':
                col_def += ' NOT NULL'
            
            if default_val:
                col_def += f' DEFAULT {default_val}'
            
            if i < len(columns) - 1:
                col_def += ','
            
            schema_sql += f'{col_def}\n'
        
        schema_sql += ');\n\n'
    
    # Close connection
    cursor.close()
    conn.close()
    
    # Write the schema to a file
    schema_file = Path('local_database_schema_actual.sql')
    with open(schema_file, 'w', encoding='utf-8') as f:
        f.write(schema_sql)
    
    print(f'✅ Generated schema from LOCAL database: {schema_file}')
    print(f'   Total tables documented: {len(tables)}')
    for table in tables:
        print(f'   - {table[0]}')
    
except psycopg2.OperationalError as e:
    print(f'❌ Could not connect to local database: {e}')