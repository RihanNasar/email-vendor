"""
Database Migration Script to Update Enum Values
Converts uppercase enum values to lowercase to match the application code.

Handles:
- email_category enum (OTHER -> other, etc.)
- email_status enum (IGNORED -> ignored)

Run this script once to fix the database enum values.
"""

from sqlalchemy import create_engine, text
from app.config import settings
import os

def update_email_category_enum(conn):
    """Update the email_category enum from uppercase to lowercase"""
    
    print("\n--- Migrating email_category enum ---")
    
    try:
        # Step 1: Create new enum type with lowercase values
        print("1. Creating new enum type with lowercase values...")
        conn.execute(text("""
            CREATE TYPE email_category_new AS ENUM (
                'shipping_request',
                'logistics_inquiry',
                'query',
                'spam',
                'other'
            );
        """))
        conn.commit()
        print("   ✓ New enum type created")
        
        # Step 2: Add temporary column with new enum type
        print("2. Adding temporary column...")
        conn.execute(text("""
            ALTER TABLE emails 
            ADD COLUMN category_new email_category_new;
        """))
        conn.commit()
        print("   ✓ Temporary column added")
        
        # Step 3: Migrate data from old column to new column (converting to lowercase)
        print("3. Migrating data to lowercase values...")
        conn.execute(text("""
            UPDATE emails 
            SET category_new = CASE 
                WHEN category::text = 'SHIPPING_REQUEST' THEN 'shipping_request'::email_category_new
                WHEN category::text = 'LOGISTICS_INQUIRY' THEN 'logistics_inquiry'::email_category_new
                WHEN category::text = 'QUERY' THEN 'query'::email_category_new
                WHEN category::text = 'SPAM' THEN 'spam'::email_category_new
                WHEN category::text = 'OTHER' THEN 'other'::email_category_new
                WHEN category::text = 'shipping_request' THEN 'shipping_request'::email_category_new
                WHEN category::text = 'logistics_inquiry' THEN 'logistics_inquiry'::email_category_new
                WHEN category::text = 'query' THEN 'query'::email_category_new
                WHEN category::text = 'spam' THEN 'spam'::email_category_new
                WHEN category::text = 'other' THEN 'other'::email_category_new
                ELSE 'other'::email_category_new
            END;
        """))
        conn.commit()
        print("   ✓ Data migrated")
        
        # Step 4: Drop old column
        print("4. Dropping old category column...")
        conn.execute(text("""
            ALTER TABLE emails 
            DROP COLUMN category;
        """))
        conn.commit()
        print("   ✓ Old column dropped")
        
        # Step 5: Rename new column to original name
        print("5. Renaming new column...")
        conn.execute(text("""
            ALTER TABLE emails 
            RENAME COLUMN category_new TO category;
        """))
        conn.commit()
        print("   ✓ Column renamed")
        
        # Step 6: Drop old enum type
        print("6. Dropping old enum type...")
        conn.execute(text("""
            DROP TYPE email_category;
        """))
        conn.commit()
        print("   ✓ Old enum type dropped")
        
        # Step 7: Rename new enum type to original name
        print("7. Renaming enum type...")
        conn.execute(text("""
            ALTER TYPE email_category_new RENAME TO email_category;
        """))
        conn.commit()
        print("   ✓ Enum type renamed")
        
        # Step 8: Set default value
        print("8. Setting default value...")
        conn.execute(text("""
            ALTER TABLE emails 
            ALTER COLUMN category SET DEFAULT 'other'::email_category;
        """))
        conn.commit()
        print("   ✓ Default value set")
        
        print("✅ email_category migration completed!")
        
    except Exception as e:
        print(f"\n❌ email_category migration failed: {e}")
        # Try to clean up
        try:
            conn.execute(text("DROP TYPE IF EXISTS email_category_new CASCADE;"))
            conn.commit()
        except:
            pass
        raise


def update_email_status_enum(conn):
    """Update the email_status enum to ensure IGNORED is lowercase"""
    
    print("\n--- Migrating email_status enum ---")
    
    try:
        # Check if the enum needs updating
        result = conn.execute(text("""
            SELECT EXISTS (
                SELECT 1 FROM pg_enum 
                WHERE enumtypid = 'email_status'::regtype 
                AND enumlabel = 'IGNORED'
            );
        """))
        has_uppercase_ignored = result.scalar()
        
        if not has_uppercase_ignored:
            print("ℹ️  email_status enum already correct (no uppercase IGNORED found)")
            return
        
        # Step 1: Create new enum type with lowercase values
        print("1. Creating new enum type with lowercase values...")
        conn.execute(text("""
            CREATE TYPE email_status_new AS ENUM (
                'unprocessed',
                'processing',
                'completed',
                'failed',
                'ignored'
            );
        """))
        conn.commit()
        print("   ✓ New enum type created")
        
        # Step 2: Add temporary column
        print("2. Adding temporary column...")
        conn.execute(text("""
            ALTER TABLE emails 
            ADD COLUMN status_new email_status_new;
        """))
        conn.commit()
        print("   ✓ Temporary column added")
        
        # Step 3: Migrate data
        print("3. Migrating data to lowercase values...")
        conn.execute(text("""
            UPDATE emails 
            SET status_new = CASE 
                WHEN status::text = 'IGNORED' THEN 'ignored'::email_status_new
                WHEN status::text = 'ignored' THEN 'ignored'::email_status_new
                WHEN status::text = 'unprocessed' THEN 'unprocessed'::email_status_new
                WHEN status::text = 'processing' THEN 'processing'::email_status_new
                WHEN status::text = 'completed' THEN 'completed'::email_status_new
                WHEN status::text = 'failed' THEN 'failed'::email_status_new
                ELSE 'unprocessed'::email_status_new
            END;
        """))
        conn.commit()
        print("   ✓ Data migrated")
        
        # Step 4: Drop old column
        print("4. Dropping old status column...")
        conn.execute(text("""
            ALTER TABLE emails 
            DROP COLUMN status;
        """))
        conn.commit()
        print("   ✓ Old column dropped")
        
        # Step 5: Rename new column
        print("5. Renaming new column...")
        conn.execute(text("""
            ALTER TABLE emails 
            RENAME COLUMN status_new TO status;
        """))
        conn.commit()
        print("   ✓ Column renamed")
        
        # Step 6: Drop old enum type
        print("6. Dropping old enum type...")
        conn.execute(text("""
            DROP TYPE email_status;
        """))
        conn.commit()
        print("   ✓ Old enum type dropped")
        
        # Step 7: Rename new enum type
        print("7. Renaming enum type...")
        conn.execute(text("""
            ALTER TYPE email_status_new RENAME TO email_status;
        """))
        conn.commit()
        print("   ✓ Enum type renamed")
        
        # Step 8: Set default value
        print("8. Setting default value...")
        conn.execute(text("""
            ALTER TABLE emails 
            ALTER COLUMN status SET DEFAULT 'unprocessed'::email_status;
        """))
        conn.commit()
        print("   ✓ Default value set")
        
        print("✅ email_status migration completed!")
        
    except Exception as e:
        print(f"\n❌ email_status migration failed: {e}")
        # Try to clean up
        try:
            conn.execute(text("DROP TYPE IF EXISTS email_status_new CASCADE;"))
            conn.commit()
        except:
            pass
        raise


def run_migration():
    """Run all enum migrations"""
    
    # Get database URL from environment or settings
    database_url = os.getenv('DATABASE_URL') or settings.database_url
    
    print(f"Connecting to database...")
    engine = create_engine(database_url)
    
    with engine.connect() as conn:
        print("Starting enum migrations...\n")
        
        try:
            # Migrate email_category enum
            update_email_category_enum(conn)
            
            # Migrate email_status enum
            update_email_status_enum(conn)
            
            print("\n" + "=" * 60)
            print("✅ ALL MIGRATIONS COMPLETED SUCCESSFULLY!")
            print("=" * 60)
            print("\nChanges made:")
            print("  • email_category: UPPERCASE → lowercase")
            print("  • email_status: IGNORED → ignored")
            
        except Exception as e:
            print(f"\n❌ Migration failed: {e}")
            print("\nRolling back changes...")
            conn.rollback()
            raise

if __name__ == "__main__":
    print("=" * 60)
    print("Database Enum Migration Script")
    print("=" * 60)
    print()
    print("This will update the following enums:")
    print("  1. email_category: UPPERCASE → lowercase")
    print("  2. email_status: IGNORED → ignored")
    print()
    
    response = input("Continue with migration? (yes/no): ")
    if response.lower() != 'yes':
        print("Migration cancelled.")
        exit(0)
    
    print()
    run_migration()
    print()
    print("✓ You can now restart your application.")
    print("✓ All enum values are now lowercase.")
