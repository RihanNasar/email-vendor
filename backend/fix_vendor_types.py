"""
Fix vendor_type enum value in database
Updates 'shipping' to 'freight_forwarder'
"""
import sys
sys.path.insert(0, 'E:\\builds\\aifirelab\\emailvendor\\backend')

from sqlalchemy import text
from app.models.database import SessionLocal, engine
from app.config import get_db_url

db = SessionLocal()

try:
    print("=" * 60)
    print("FIXING VENDOR_TYPE ENUM VALUES")
    print("=" * 60)
    
    # Check current vendor_type values
    result = db.execute(text("SELECT id, name, email, vendor_type FROM vendors"))
    vendors = result.fetchall()
    
    print(f"\nFound {len(vendors)} vendors:")
    for vendor in vendors:
        print(f"  ID {vendor[0]}: {vendor[1]} - Type: {vendor[3]}")
    
    # Update 'shipping' to 'freight_forwarder'
    update_result = db.execute(
        text("UPDATE vendors SET vendor_type = 'freight_forwarder' WHERE vendor_type = 'shipping'")
    )
    db.commit()
    
    updated_count = update_result.rowcount
    print(f"\n✅ Updated {updated_count} vendor(s) from 'shipping' to 'freight_forwarder'")
    
    # Verify
    result = db.execute(text("SELECT id, name, vendor_type FROM vendors"))
    vendors = result.fetchall()
    
    print(f"\nCurrent vendor types:")
    for vendor in vendors:
        print(f"  ID {vendor[0]}: {vendor[1]} - Type: {vendor[2]}")
    
    # Check for any invalid types
    valid_types = ['freight_forwarder', 'customs_broker', 'logistics', 'courier', 'warehouse']
    invalid = [v for v in vendors if v[2] not in valid_types]
    
    if invalid:
        print(f"\n⚠️ Warning: {len(invalid)} vendors still have invalid types:")
        for v in invalid:
            print(f"  ID {v[0]}: {v[1]} - Type: {v[2]}")
    else:
        print(f"\n✅ All vendor types are now valid!")
    
    print("\n" + "=" * 60)
    
except Exception as e:
    print(f"\n❌ Error: {e}")
    import traceback
    traceback.print_exc()
    db.rollback()
finally:
    db.close()
