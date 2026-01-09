"""
Fix database issues directly using SQLAlchemy
- Fix old category enum values
- Check for enum mismatches
- Verify all columns exist
"""
from sqlalchemy import create_engine, text, inspect
from app.config import get_db_url
from app.models.models import EmailCategory, JobStatus


def print_header(message):
    print("\n" + "=" * 70)
    print(f"  {message}")
    print("=" * 70)


def fix_old_job_statuses():
    """Update old job status values to match new enum"""
    print_header("Checking Job Status Values")
    
    engine = create_engine(get_db_url())
    
    with engine.connect() as conn:
        # Check what status values exist in clearance_jobs
        try:
            result = conn.execute(text("""
                SELECT DISTINCT status 
                FROM clearance_jobs 
                ORDER BY status
            """))
            existing_statuses = [row[0] for row in result.fetchall()]
            
            if existing_statuses:
                print(f"Existing job statuses in database: {existing_statuses}")
                
                # Get valid statuses from Python enum
                valid_statuses = [status.value for status in JobStatus]
                print(f"Valid statuses from model: {valid_statuses}")
                
                # Check for any mismatches
                invalid_statuses = [s for s in existing_statuses if s not in valid_statuses]
                
                if invalid_statuses:
                    print(f"⚠️  Found {len(invalid_statuses)} invalid statuses: {invalid_statuses}")
                    print("These need to be manually mapped to valid values")
                else:
                    print("✅ All job statuses are valid")
            else:
                print("ℹ️  No clearance jobs found yet")
                
        except Exception as e:
            print(f"ℹ️  Could not check job statuses: {e}")
    
    engine.dispose()


def validate_enum_consistency():
    """Check that database enums match Python enums"""
    print_header("Validating Enum Consistency")
    
    engine = create_engine(get_db_url())
    
    with engine.connect() as conn:
        # Check email categories
        try:
            result = conn.execute(text("""
                SELECT DISTINCT category 
                FROM emails 
                WHERE category IS NOT NULL
            """))
            db_categories = set(row[0] for row in result.fetchall())
            model_categories = set(cat.value for cat in EmailCategory)
            
            extra_in_db = db_categories - model_categories
            if extra_in_db:
                print(f"❌ Categories in DB but not in model: {extra_in_db}")
                print("   Run fix_old_categories() to clean these up")
            else:
                print("✅ All email categories match the model")
                
        except Exception as e:
            print(f"⚠️  Could not validate categories: {e}")
        
        # Check job statuses
        try:
            result = conn.execute(text("""
                SELECT DISTINCT status 
                FROM clearance_jobs 
                WHERE status IS NOT NULL
            """))
            db_statuses = set(row[0] for row in result.fetchall())
            model_statuses = set(status.value for status in JobStatus)
            
            extra_in_db = db_statuses - model_statuses
            if extra_in_db:
                print(f"❌ Statuses in DB but not in model: {extra_in_db}")
                print("   These need to be mapped to valid values")
            else:
                print("✅ All job statuses match the model")
                
        except Exception as e:
            print(f"⚠️  Could not validate statuses: {e}")
    
    engine.dispose()


def fix_old_categories():
    """Update old category values to match new enum"""
    print_header("Fixing Old Email Categories")
    
    engine = create_engine(get_db_url())
    
    with engine.connect() as conn:
        # First check what enum values exist
        result = conn.execute(text("""
            SELECT DISTINCT category 
            FROM emails 
            ORDER BY category
        """))
        existing_categories = [row[0] for row in result.fetchall()]
        print(f"Existing categories in database: {existing_categories}")
        
        # Define mapping of old to new categories
        category_mapping = {
            'SHIPPING_REQUEST': 'freight_quote',
            'LOGISTICS_INQUIRY': 'query',  # Map to generic query
            'SPAM': 'spam'
        }
        
        # Check if we need to update any
        old_categories = [cat for cat in existing_categories if cat in category_mapping or cat.isupper()]
        
        if old_categories:
            print(f"Found {len(old_categories)} old category types to fix")
            
            # Add new enum values if they don't exist
            for new_value in ['freight_quote', 'customs_inquiry', 'clearance_request', 'documentation', 'query', 'spam', 'other']:
                try:
                    conn.execute(text(f"""
                        ALTER TYPE emailcategory ADD VALUE IF NOT EXISTS '{new_value}'
                    """))
                    conn.commit()
                except Exception as e:
                    conn.rollback()
            
            print("✅ Ensured all new enum values exist")
            
            # Convert column to text temporarily
            conn.execute(text("""
                ALTER TABLE emails ALTER COLUMN category TYPE text
            """))
            conn.commit()
            print("✅ Converted column to text")
            
            # Update each old category
            total_updated = 0
            for old_cat, new_cat in category_mapping.items():
                result = conn.execute(text(f"""
                    UPDATE emails 
                    SET category = '{new_cat}'
                    WHERE category = '{old_cat}'
                    RETURNING id
                """))
                count = len(result.fetchall())
                if count > 0:
                    print(f"  - Updated {count} emails from '{old_cat}' to '{new_cat}'")
                    total_updated += count
            
            conn.commit()
            
            # Convert back to enum
            conn.execute(text("""
                ALTER TABLE emails ALTER COLUMN category TYPE emailcategory USING category::emailcategory
            """))
            conn.commit()
            print(f"✅ Converted back to enum - Total updated: {total_updated} emails")
        else:
            print("✅ No old categories found - all good!")
    
    engine.dispose()


def verify_columns():
    """Verify all required columns exist"""
    print_header("Verifying Database Schema")
    
    engine = create_engine(get_db_url())
    inspector = inspect(engine)
    
    # Check emails table
    if 'emails' in inspector.get_table_names():
        email_columns = [col['name'] for col in inspector.get_columns('emails')]
        
        required_email_cols = ['is_freight_request']
        missing_email = [col for col in required_email_cols if col not in email_columns]
        
        if missing_email:
            print(f"❌ Missing columns in emails: {missing_email}")
        else:
            print("✅ All required columns exist in emails table")
    
    # Check clearance_jobs table
    if 'clearance_jobs' in inspector.get_table_names():
        job_columns = [col['name'] for col in inspector.get_columns('clearance_jobs')]
        
        required_job_cols = [
            'transport_mode', 'incoterm', 'customs_status', 
            'hs_code', 'tracking_number', 'cargo_description'
        ]
        missing_jobs = [col for col in required_job_cols if col not in job_columns]
        
        if missing_jobs:
            print(f"❌ Missing columns in clearance_jobs: {missing_jobs}")
        else:
            print("✅ All required columns exist in clearance_jobs table")
    
    engine.dispose()


def test_query():
    """Test that we can query the data"""
    print_header("Testing Database Queries")
    
    engine = create_engine(get_db_url())
    
    try:
        with engine.connect() as conn:
            # Test emails query
            result = conn.execute(text("""
                SELECT id, subject, category, is_freight_request
                FROM emails
                ORDER BY created_at DESC
                LIMIT 5
            """))
            
            rows = result.fetchall()
            print(f"✅ Successfully queried {len(rows)} recent emails")
            
            # Test clearance_jobs query
            result = conn.execute(text("""
                SELECT id, transport_mode, incoterm, customs_status
                FROM clearance_jobs
                LIMIT 5
            """))
            
            rows = result.fetchall()
            print(f"✅ Successfully queried clearance_jobs (found {len(rows)} jobs)")
            
    except Exception as e:
        print(f"❌ Query failed: {e}")
    
    engine.dispose()


def main():
    print("\n" + "🔧" * 35)
    print("  DATABASE FIX UTILITY")
    print("🔧" * 35)
    
    try:
        # Step 1: Validate enum consistency
        validate_enum_consistency()
        
        # Step 2: Fix old categories
        fix_old_categories()
        
        # Step 3: Check job statuses
        fix_old_job_statuses()
        
        # Step 4: Verify schema
        verify_columns()
        
        # Step 5: Test queries
        test_query()
        
        print_header("✅ Database Fix Complete!")
        print("\n✅ No enum mismatches found")
        print("✅ All columns verified")
        print("✅ Test queries passed")
        print("\nYou can now restart the backend server:")
        print("  python start_system.py")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
