"""
Database Migration: Add Shipment Reference Tracking

This migration adds reference number fields to the shipment_sessions table
to enable linking follow-up emails to existing shipments even when they're
in different email threads.

Run this script to apply the migration:
    python migrate_add_shipment_references.py
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy import create_engine, text
from app.config import settings

def run_migration():
    """Run the migration to add shipment reference fields"""
    
    print("=" * 60)
    print("Starting Migration: Add Shipment Reference Tracking")
    print("=" * 60)
    
    # Create database engine
    engine = create_engine(settings.database_url)
    
    try:
        with engine.connect() as conn:
            print("\n[1/6] Adding hs_code column...")
            conn.execute(text("""
                ALTER TABLE shipment_sessions 
                ADD COLUMN IF NOT EXISTS hs_code VARCHAR(100)
            """))
            conn.commit()
            print("✓ hs_code column added")
            
            print("\n[2/6] Adding tracking_number column...")
            conn.execute(text("""
                ALTER TABLE shipment_sessions 
                ADD COLUMN IF NOT EXISTS tracking_number VARCHAR(100)
            """))
            conn.commit()
            print("✓ tracking_number column added")
            
            print("\n[3/6] Adding booking_number column...")
            conn.execute(text("""
                ALTER TABLE shipment_sessions 
                ADD COLUMN IF NOT EXISTS booking_number VARCHAR(100)
            """))
            conn.commit()
            print("✓ booking_number column added")
            
            print("\n[4/6] Adding reference_number column...")
            conn.execute(text("""
                ALTER TABLE shipment_sessions 
                ADD COLUMN IF NOT EXISTS reference_number VARCHAR(100)
            """))
            conn.commit()
            print("✓ reference_number column added")
            
            print("\n[5/6] Adding bill_of_lading column...")
            conn.execute(text("""
                ALTER TABLE shipment_sessions 
                ADD COLUMN IF NOT EXISTS bill_of_lading VARCHAR(100)
            """))
            conn.commit()
            print("✓ bill_of_lading column added")
            
            print("\n[6/6] Creating indexes for fast lookups...")
            indexes = [
                "CREATE INDEX IF NOT EXISTS idx_shipment_sessions_hs_code ON shipment_sessions(hs_code)",
                "CREATE INDEX IF NOT EXISTS idx_shipment_sessions_tracking_number ON shipment_sessions(tracking_number)",
                "CREATE INDEX IF NOT EXISTS idx_shipment_sessions_booking_number ON shipment_sessions(booking_number)",
                "CREATE INDEX IF NOT EXISTS idx_shipment_sessions_reference_number ON shipment_sessions(reference_number)",
                "CREATE INDEX IF NOT EXISTS idx_shipment_sessions_bill_of_lading ON shipment_sessions(bill_of_lading)"
            ]
            
            for idx_sql in indexes:
                conn.execute(text(idx_sql))
            conn.commit()
            print("✓ All indexes created")
            
        print("\n" + "=" * 60)
        print("✓ Migration completed successfully!")
        print("=" * 60)
        print("\nThe system can now:")
        print("  • Extract HS codes, tracking numbers, and other references from emails")
        print("  • Link follow-up emails to existing shipments using these references")
        print("  • Handle vendor emails with shipment details in separate threads")
        
    except Exception as e:
        print(f"\n✗ Migration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    run_migration()
