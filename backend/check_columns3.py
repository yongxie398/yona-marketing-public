from app.db import engine as app_engine
from sqlalchemy import text, inspect

inspector = inspect(app_engine)
columns = inspector.get_columns('customers')
for col in columns:
    print(f"  {col['name']}: {col['type']}")
