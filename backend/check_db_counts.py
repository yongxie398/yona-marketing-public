from app.db import engine
from sqlalchemy import text

def check_counts():
    with engine.connect() as conn:
        result = conn.execute(text('SELECT COUNT(*) FROM events'))
        print('Events count:', result.scalar())
        
        result = conn.execute(text('SELECT COUNT(*) FROM ai_contexts'))
        print('AI Contexts count:', result.scalar())
        
        result = conn.execute(text('SELECT COUNT(*) FROM ai_decisions'))
        print('AI Decisions count:', result.scalar())

if __name__ == "__main__":
    check_counts()