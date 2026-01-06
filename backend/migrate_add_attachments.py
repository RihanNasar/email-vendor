"""
Migration script to add attachment fields to emails table
Run this once to add the new columns
"""
from sqlalchemy import create_engine, text
from app.config import settings

# Construct database URL
if not settings.database_url:
    settings.database_url = f"postgresql://{settings.database_user}:{settings.database_password}@{settings.database_host}:{settings.database_port}/{settings.database_name}"

engine = create_engine(settings.database_url)

print("Adding attachment columns to emails table...")

with engine.connect() as conn:
    try:
        # Check if columns already exist
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='emails' AND column_name='attachment_count'
        """))
        
        if result.fetchone():
            print("✅ Columns already exist, skipping migration")
        else:
            # Add attachment_count column
            conn.execute(text("""
                ALTER TABLE emails 
                ADD COLUMN attachment_count INTEGER DEFAULT 0
            """))
            print("✅ Added attachment_count column")
            
            # Add attachment_info column
            conn.execute(text("""
                ALTER TABLE emails 
                ADD COLUMN attachment_info JSON
            """))
            print("✅ Added attachment_info column")
            
            # Set default values for existing records
            conn.execute(text("""
                UPDATE emails 
                SET attachment_count = 0 
                WHERE attachment_count IS NULL
            """))
            print("✅ Set default values for existing records")
            
            conn.commit()
            print("\n✅ Migration completed successfully!")
            
    except Exception as e:
        conn.rollback()
        print(f"\n❌ Migration failed: {e}")
        raise

print("\nDone! You can now restart the application.")
