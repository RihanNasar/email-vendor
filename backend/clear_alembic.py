"""Clear alembic version to re-run migration"""
from sqlalchemy import create_engine, text
from app.config import get_db_url

engine = create_engine(get_db_url())

with engine.connect() as conn:
    # Clear the alembic version table
    conn.execute(text('DELETE FROM alembic_version'))
    conn.commit()
    print('✅ Cleared alembic_version table - ready to re-run migration')
