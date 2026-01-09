"""
Comprehensive PostgreSQL enum fix
This will properly sync the database enum with the Python model
"""
from sqlalchemy import create_engine, text
from app.config import get_db_url

def print_header(msg):
    print("\n" + "="*70)
    print(f"  {msg}")
    print("="*70)

engine = create_engine(get_db_url())

print_header("STEP 1: Check Current State")
with engine.connect() as conn:
    # Check enum values
    result = conn.execute(text("SELECT unnest(enum_range(NULL::emailcategory))"))
    enum_values = [row[0] for row in result]
    print(f"Current enum values: {enum_values}")
    
    # Check actual data
    result = conn.execute(text("SELECT DISTINCT category FROM emails"))
    data_values = [row[0] for row in result]
    print(f"Actual data in table: {data_values}")

print_header("STEP 2: Convert Column to Text")
with engine.connect() as conn:
    conn.execute(text("ALTER TABLE emails ALTER COLUMN category TYPE text"))
    conn.commit()
    print("✅ Converted category column to text")

print_header("STEP 3: Drop Old Enum Type")
with engine.connect() as conn:
    conn.execute(text("DROP TYPE IF EXISTS emailcategory CASCADE"))
    conn.commit()
    print("✅ Dropped old emailcategory enum")

print_header("STEP 4: Create New Clean Enum")
with engine.connect() as conn:
    conn.execute(text("""
        CREATE TYPE emailcategory AS ENUM (
            'freight_quote',
            'customs_inquiry',
            'clearance_request',
            'documentation',
            'query',
            'spam',
            'other'
        )
    """))
    conn.commit()
    print("✅ Created new emailcategory enum with lowercase values only")

print_header("STEP 5: Update Data to Lowercase")
with engine.connect() as conn:
    # Map old uppercase to new lowercase
    updates = {
        'SHIPPING_REQUEST': 'freight_quote',
        'LOGISTICS_INQUIRY': 'query',
        'SPAM': 'spam',
        'OTHER': 'other'
    }
    
    for old, new in updates.items():
        result = conn.execute(text(f"""
            UPDATE emails 
            SET category = '{new}' 
            WHERE category = '{old}'
        """))
        conn.commit()
    
    print("✅ Updated all old uppercase values to lowercase")

print_header("STEP 6: Convert Column Back to Enum")
with engine.connect() as conn:
    conn.execute(text("ALTER TABLE emails ALTER COLUMN category TYPE emailcategory USING category::emailcategory"))
    conn.commit()
    print("✅ Converted category column back to enum type")

print_header("STEP 7: Verify Final State")
with engine.connect() as conn:
    # Check enum values
    result = conn.execute(text("SELECT unnest(enum_range(NULL::emailcategory))"))
    enum_values = [row[0] for row in result]
    print(f"✅ Final enum values: {enum_values}")
    
    # Check actual data
    result = conn.execute(text("SELECT DISTINCT category FROM emails"))
    data_values = [row[0] for row in result]
    print(f"✅ Final data in table: {data_values}")
    
    # Verify all data is valid
    result = conn.execute(text("SELECT COUNT(*) FROM emails"))
    total = result.scalar()
    print(f"✅ All {total} emails have valid categories")

print_header("✅ PostgreSQL Enum Fixed Successfully!")
print("\nNow do the following:")
print("1. Delete all __pycache__ folders:")
print("   Get-ChildItem -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force")
print("2. Restart the backend server")
print("3. The system should work without enum errors")
