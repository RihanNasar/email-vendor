"""
Fix vendor_type enum mismatch
"""
import sys
sys.path.insert(0, 'E:\\builds\\aifirelab\\emailvendor\\backend')

from app.models.database import SessionLocal
from app.config import get_db_url
import psycopg2

db_url = get_db_url()

# Parse connection string
# Format: postgresql://user:password@host:port/database
parts = db_url.replace('postgresql://', '').split('@')
user_pass = parts[0].split(':')
host_port_db = parts[1].split('/')
host_port = host_port_db[0].split(':')

user = user_pass[0]
password = user_pass[1]
host = host_port[0]
port = host_port[1] if len(host_port) > 1 else '5432'
database = host_port_db[1]

print(f"Connecting to: {host}:{port}/{database}")

conn = psycopg2.connect(
    host=host,
    port=port,
    database=database,
    user=user,
    password=password
)
conn.autocommit = True
cursor = conn.cursor()

print("\n" + "=" * 60)
print("FIXING VENDOR TYPE ENUM")
print("=" * 60)

# Check current vendor_type values
print("\n1. Current vendor_type values:")
cursor.execute("SELECT DISTINCT vendor_type FROM vendors;")
current_types = cursor.fetchall()
for row in current_types:
    print(f"   - {row[0]}")

# Update 'shipping' to 'freight_forwarder'
print("\n2. Updating 'shipping' to 'freight_forwarder'...")
cursor.execute("""
    UPDATE vendors 
    SET vendor_type = 'freight_forwarder' 
    WHERE vendor_type = 'shipping';
""")
updated_count = cursor.rowcount
print(f"   ✓ Updated {updated_count} vendors")

# Check final values
print("\n3. Final vendor_type values:")
cursor.execute("SELECT DISTINCT vendor_type FROM vendors;")
final_types = cursor.fetchall()
for row in final_types:
    print(f"   - {row[0]}")

print("\n" + "=" * 60)
print("✅ Vendor type enum fixed!")
print("=" * 60)

cursor.close()
conn.close()
