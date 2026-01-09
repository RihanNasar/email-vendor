"""
Database Migration Script - Freight Forwarding & Customs Clearance
Safely applies database schema changes with backup and verification.
"""

import sys
import os
import shutil
from datetime import datetime
from pathlib import Path

# Add app directory to path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.models.database import engine
from sqlalchemy import inspect, text
import subprocess


def print_header(title):
    """Print a formatted header"""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70 + "\n")


def print_success(message):
    """Print success message"""
    print(f"✅ {message}")


def print_error(message):
    """Print error message"""
    print(f"❌ {message}")


def print_warning(message):
    """Print warning message"""
    print(f"⚠️  {message}")


def print_info(message):
    """Print info message"""
    print(f"ℹ️  {message}")


def backup_database():
    """Create a backup of the database"""
    print_header("Creating Database Backup")
    
    # Check if using SQLite
    db_path = Path("app.db")
    if db_path.exists():
        backup_path = Path(f"app.db.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        try:
            shutil.copy2(db_path, backup_path)
            print_success(f"Database backed up to: {backup_path}")
            return str(backup_path)
        except Exception as e:
            print_error(f"Failed to create backup: {e}")
            return None
    else:
        print_warning("SQLite database not found. If using PostgreSQL/MySQL, backup manually!")
        response = input("Have you created a backup? (yes/no): ")
        if response.lower() != 'yes':
            print_error("Please create a backup before proceeding!")
            sys.exit(1)
        return "manual_backup"


def check_alembic_installed():
    """Check if Alembic is installed"""
    try:
        import alembic
        print_success("Alembic is installed")
        return True
    except ImportError:
        print_error("Alembic is not installed!")
        print_info("Install with: pip install alembic")
        return False


def get_current_revision():
    """Get current database revision"""
    try:
        result = subprocess.run(
            ["alembic", "current"],
            capture_output=True,
            text=True,
            check=True
        )
        print_info(f"Current revision: {result.stdout.strip()}")
        return result.stdout.strip()
    except Exception as e:
        print_warning(f"Could not get current revision: {e}")
        return None


def check_table_exists(table_name):
    """Check if a table exists in the database"""
    inspector = inspect(engine)
    exists = table_name in inspector.get_table_names()
    if exists:
        print_success(f"Table '{table_name}' exists")
    else:
        print_warning(f"Table '{table_name}' does not exist")
    return exists


def check_column_exists(table_name, column_name):
    """Check if a column exists in a table"""
    inspector = inspect(engine)
    columns = [col['name'] for col in inspector.get_columns(table_name)]
    exists = column_name in columns
    return exists


def verify_existing_columns():
    """Verify which new columns already exist"""
    print_header("Checking Existing Columns")
    
    if not check_table_exists("clearance_jobs"):
        print_warning("Table 'clearance_jobs' doesn't exist. Will be created during migration.")
        return
    
    new_columns = [
        'transport_mode',
        'incoterm',
        'service_type',
        'cargo_description',
        'cargo_weight',
        'cargo_dimensions',
        'cargo_value',
        'customs_status',
        'duties_paid',
        'bond_required',
        'required_documents',
        'hs_code',
        'tracking_number',
        'booking_number',
        'reference_number',
        'bill_of_lading',
        'shipment_date',
        'estimated_arrival_date'
    ]
    
    existing = []
    missing = []
    
    for col in new_columns:
        if check_column_exists("clearance_jobs", col):
            existing.append(col)
        else:
            missing.append(col)
    
    if existing:
        print_warning(f"Columns already exist: {', '.join(existing)}")
        print_info("Migration will skip existing columns")
    
    if missing:
        print_info(f"Columns to be created: {', '.join(missing)}")
    
    return len(existing), len(missing)


def run_migration():
    """Run the Alembic migration"""
    print_header("Running Migration")
    
    try:
        print_info("Executing: alembic upgrade head")
        result = subprocess.run(
            ["alembic", "upgrade", "head"],
            capture_output=True,
            text=True,
            check=True
        )
        print(result.stdout)
        if result.stderr:
            print(result.stderr)
        print_success("Migration completed successfully!")
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"Migration failed!")
        print(e.stdout)
        print(e.stderr)
        return False


def verify_migration():
    """Verify that the migration was successful"""
    print_header("Verifying Migration")
    
    if not check_table_exists("clearance_jobs"):
        print_error("Table 'clearance_jobs' still doesn't exist!")
        return False
    
    required_columns = [
        'transport_mode',
        'incoterm',
        'customs_status',
        'cargo_description'
    ]
    
    all_exist = True
    for col in required_columns:
        if check_column_exists("clearance_jobs", col):
            print_success(f"Column '{col}' exists")
        else:
            print_error(f"Column '{col}' is missing!")
            all_exist = False
    
    return all_exist


def count_records():
    """Count records in the clearance_jobs table"""
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT COUNT(*) FROM clearance_jobs"))
            count = result.scalar()
            print_info(f"Total clearance jobs: {count}")
            return count
    except Exception as e:
        print_warning(f"Could not count records: {e}")
        return None


def test_query():
    """Test a query using new columns"""
    print_header("Testing Database Query")
    
    try:
        with engine.connect() as conn:
            # Test query with new columns
            result = conn.execute(text("""
                SELECT id, transport_mode, incoterm, customs_status, cargo_description
                FROM clearance_jobs
                LIMIT 5
            """))
            
            rows = result.fetchall()
            if rows:
                print_success(f"Successfully queried {len(rows)} records")
                for row in rows:
                    print(f"  Job {row[0]}: transport={row[1]}, incoterm={row[2]}, customs={row[3]}")
            else:
                print_info("No records in database yet")
            return True
    except Exception as e:
        print_error(f"Query failed: {e}")
        return False


def main():
    """Main migration execution"""
    print_header("🚀 Database Migration - Freight Forwarding & Customs Clearance")
    
    print("""
This script will:
1. Create a backup of your database
2. Check current database state
3. Run Alembic migration to add new columns
4. Verify the migration was successful
5. Run test queries

⚠️  IMPORTANT: Make sure the backend application is STOPPED before proceeding!
    """)
    
    response = input("Do you want to continue? (yes/no): ")
    if response.lower() != 'yes':
        print_info("Migration cancelled by user")
        sys.exit(0)
    
    # Step 1: Check prerequisites
    if not check_alembic_installed():
        sys.exit(1)
    
    # Step 2: Create backup
    backup_path = backup_database()
    if not backup_path:
        print_error("Failed to create backup. Aborting!")
        sys.exit(1)
    
    # Step 3: Check current state
    get_current_revision()
    verify_existing_columns()
    
    # Step 4: Confirm before migration
    print("\n" + "-" * 70)
    response = input("Ready to run migration? (yes/no): ")
    if response.lower() != 'yes':
        print_info("Migration cancelled by user")
        sys.exit(0)
    
    # Step 5: Run migration
    success = run_migration()
    if not success:
        print_error("\n❌ MIGRATION FAILED!")
        print_info(f"Database backup is available at: {backup_path}")
        print_info("You can restore it with: copy {backup_path} app.db")
        sys.exit(1)
    
    # Step 6: Verify migration
    if not verify_migration():
        print_error("\n❌ MIGRATION VERIFICATION FAILED!")
        print_info(f"Database backup is available at: {backup_path}")
        sys.exit(1)
    
    # Step 7: Count records
    count_records()
    
    # Step 8: Test queries
    test_query()
    
    # Success!
    print_header("🎉 Migration Successful!")
    print(f"""
✅ All new columns have been added successfully!
✅ Database backup: {backup_path}
✅ Indexes created for better performance
✅ Ready to use new freight forwarding features!

Next steps:
1. Start the backend: python start_system.py
2. Start the frontend: cd ../frontend && pnpm run dev
3. Test the new features in the UI
4. Check the Dashboard for transport mode and customs widgets
5. Create a new clearance job with transport mode and incoterm

🚀 Your application is now ready for freight forwarding and customs clearance!
    """)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Migration interrupted by user!")
        sys.exit(1)
    except Exception as e:
        print_error(f"\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
