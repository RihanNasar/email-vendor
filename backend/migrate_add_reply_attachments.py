"""
Add attachment fields to email_responses table

Run this migration: python migrate_add_reply_attachments.py
"""
import os
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import text
from app.models.database import engine

def run_migration():
    """Add attachment_count and attachment_info columns to email_responses"""
    
    sql = """
    -- Add attachment fields to email_responses table
    ALTER TABLE email_responses ADD COLUMN IF NOT EXISTS attachment_count INTEGER DEFAULT 0;
    ALTER TABLE email_responses ADD COLUMN IF NOT EXISTS attachment_info JSON;
    """
    
    print("[MIGRATION] Adding attachment fields to email_responses table...")
    
    try:
        with engine.begin() as conn:
            conn.execute(text(sql))
        print("[MIGRATION] ✓ Successfully added attachment_count and attachment_info columns")
        print("[MIGRATION] ✓ Migration complete!")
        return True
    except Exception as e:
        print(f"[MIGRATION] ✗ Error: {e}")
        return False

if __name__ == "__main__":
    success = run_migration()
    sys.exit(0 if success else 1)
