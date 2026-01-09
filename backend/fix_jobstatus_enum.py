"""Fix PostgreSQL jobstatus enum - clean up and migrate data"""
import sys
import os
from sqlalchemy import create_engine, text

# Get database URL from environment or use default
DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql://postgres:user@localhost:5432/emailvendor-local')

def fix_enum():
    """Fix PostgreSQL jobstatus enum"""
    print("\n" + "="*60)
    print("PostgreSQL jobstatus Enum Fix")
    print("="*60)
    
    engine = create_engine(DATABASE_URL)
    
    with engine.connect() as conn:
        # Step 1: Check current enum values
        print("\nStep 1: Checking current enum values...")
        result = conn.execute(text("""
            SELECT enumlabel 
            FROM pg_enum 
            WHERE enumtypid = (SELECT oid FROM pg_type WHERE typname = 'jobstatus')
            ORDER BY enumsortorder;
        """))
        enum_values = [row[0] for row in result]
        print(f"  Current enum values: {enum_values}")
        
        # Step 2: Check actual data
        print("\nStep 2: Checking actual data in clearance_jobs...")
        result = conn.execute(text("""
            SELECT status, COUNT(*) 
            FROM clearance_jobs 
            GROUP BY status 
            ORDER BY COUNT(*) DESC;
        """))
        data_distribution = list(result)
        print("  Status distribution:")
        for status, count in data_distribution:
            print(f"    - {status}: {count} jobs")
        
        # Step 3: Convert column to TEXT
        print("\nStep 3: Converting status column to TEXT...")
        conn.execute(text("""
            ALTER TABLE clearance_jobs 
            ALTER COLUMN status TYPE TEXT;
        """))
        conn.commit()
        print("  ✅ Converted to TEXT")
        
        # Step 4: Drop old enum
        print("\nStep 4: Dropping old jobstatus enum...")
        conn.execute(text("DROP TYPE IF EXISTS jobstatus CASCADE;"))
        conn.commit()
        print("  ✅ Dropped old enum")
        
        # Step 5: Create new clean enum with lowercase values
        print("\nStep 5: Creating new clean jobstatus enum...")
        conn.execute(text("""
            CREATE TYPE jobstatus AS ENUM (
                'draft',
                'documentation_pending',
                'submitted',
                'in_transit',
                'customs_processing',
                'customs_hold',
                'cleared',
                'released',
                'delivered',
                'cancelled'
            );
        """))
        conn.commit()
        print("  ✅ Created new enum with lowercase values")
        
        # Step 6: Update data - map old values to new
        print("\nStep 6: Migrating data to new enum values...")
        
        # Map uppercase to lowercase
        migrations = {
            'DRAFT': 'draft',
            'INCOMPLETE': 'draft',  # Map INCOMPLETE to draft
            'DOCUMENTATION_PENDING': 'documentation_pending',
            'SUBMITTED': 'submitted',
            'IN_TRANSIT': 'in_transit',
            'CUSTOMS_PROCESSING': 'customs_processing',
            'CUSTOMS_HOLD': 'customs_hold',
            'CLEARED': 'cleared',
            'RELEASED': 'released',
            'DELIVERED': 'delivered',
            'COMPLETE': 'delivered',  # Map COMPLETE to delivered
            'CANCELLED': 'cancelled'
        }
        
        for old_value, new_value in migrations.items():
            result = conn.execute(text(f"""
                UPDATE clearance_jobs 
                SET status = '{new_value}' 
                WHERE status = '{old_value}';
            """))
            if result.rowcount > 0:
                print(f"  - Migrated {result.rowcount} jobs from '{old_value}' to '{new_value}'")
        
        conn.commit()
        print("  ✅ Data migration complete")
        
        # Step 7: Convert column back to enum
        print("\nStep 7: Converting status column back to jobstatus enum...")
        conn.execute(text("""
            ALTER TABLE clearance_jobs 
            ALTER COLUMN status TYPE jobstatus 
            USING status::jobstatus;
        """))
        conn.commit()
        print("  ✅ Converted to enum type")
        
        # Step 8: Verify
        print("\nStep 8: Verifying final state...")
        result = conn.execute(text("""
            SELECT status, COUNT(*) 
            FROM clearance_jobs 
            GROUP BY status 
            ORDER BY COUNT(*) DESC;
        """))
        final_distribution = list(result)
        print("  Final status distribution:")
        for status, count in final_distribution:
            print(f"    - {status}: {count} jobs")
        
        # Check if all values are valid
        result = conn.execute(text("""
            SELECT COUNT(*) FROM clearance_jobs;
        """))
        total = result.fetchone()[0]
        print(f"\n  ✅ All {total} jobs have valid status values")
        
        print("\n" + "="*60)
        print("✅ PostgreSQL jobstatus Enum Fixed Successfully!")
        print("="*60)
        print("\nNext steps:")
        print("1. Clear Python cache: Get-ChildItem -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force")
        print("2. Restart the backend server")

if __name__ == "__main__":
    try:
        fix_enum()
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
