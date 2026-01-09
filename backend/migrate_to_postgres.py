"""
Database Migration Script: SQLite to PostgreSQL
This script migrates data from SQLite to PostgreSQL
"""
import sqlite3
import psycopg2
from psycopg2.extras import execute_values
import json
from datetime import datetime

# SQLite source
SQLITE_DB = "emailvendor.db"

# PostgreSQL target (Update these with your Azure credentials)
POSTGRES_CONFIG = {
    "host": "your-server.postgres.database.azure.com",
    "database": "emailvendor",
    "user": "emailvendor_admin",
    "password": "YOUR_PASSWORD",
    "port": 5432,
    "sslmode": "require"  # Azure requires SSL
}


def create_postgres_schema(pg_conn):
    """Create PostgreSQL schema matching SQLAlchemy models"""
    cursor = pg_conn.cursor()
    
    # Create ENUM types
    cursor.execute("""
        DO $$ BEGIN
            CREATE TYPE emailstatus AS ENUM ('unprocessed', 'processing', 'completed', 'failed', 'ignored');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    cursor.execute("""
        DO $$ BEGIN
            CREATE TYPE emailcategory AS ENUM ('freight_quote', 'customs_inquiry', 'clearance_request', 
                                              'documentation', 'query', 'spam', 'other');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    cursor.execute("""
        DO $$ BEGIN
            CREATE TYPE jobstatus AS ENUM ('draft', 'documentation_pending', 'submitted', 'in_transit', 
                                          'customs_processing', 'customs_hold', 'cleared', 'released', 
                                          'delivered', 'cancelled');
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    
    # Create emails table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS emails (
            id SERIAL PRIMARY KEY,
            message_id VARCHAR(255) UNIQUE NOT NULL,
            thread_id VARCHAR(255),
            is_forwarded BOOLEAN DEFAULT FALSE,
            is_reply BOOLEAN DEFAULT FALSE,
            sender_email VARCHAR(255) NOT NULL,
            sender_name VARCHAR(255),
            subject TEXT,
            body TEXT,
            body_html TEXT,
            attachment_count INTEGER DEFAULT 0,
            attachment_info JSONB,
            category emailcategory DEFAULT 'other',
            custom_category VARCHAR(100),
            is_freight_request BOOLEAN DEFAULT FALSE,
            status emailstatus DEFAULT 'unprocessed',
            processed_at TIMESTAMP,
            error_message TEXT,
            received_at TIMESTAMP NOT NULL,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_emails_sender ON emails(sender_email);
        CREATE INDEX IF NOT EXISTS idx_emails_thread ON emails(thread_id);
        CREATE INDEX IF NOT EXISTS idx_emails_category ON emails(custom_category);
    """)
    
    # Create clearance_jobs table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS clearance_jobs (
            id SERIAL PRIMARY KEY,
            email_id INTEGER REFERENCES emails(id),
            
            -- Shipment Info
            origin_country VARCHAR(100),
            destination_country VARCHAR(100),
            transport_mode VARCHAR(50),
            incoterms VARCHAR(50),
            cargo_description TEXT,
            total_weight FLOAT,
            total_volume FLOAT,
            container_count INTEGER,
            hs_codes TEXT,
            
            -- Sender/Recipient
            sender_name VARCHAR(255),
            sender_company VARCHAR(255),
            sender_address TEXT,
            sender_city VARCHAR(100),
            sender_country VARCHAR(100),
            recipient_name VARCHAR(255),
            recipient_company VARCHAR(255),
            recipient_address TEXT,
            recipient_city VARCHAR(100),
            recipient_country VARCHAR(100),
            
            -- Clearance Details
            customs_value FLOAT,
            customs_currency VARCHAR(10),
            customs_status VARCHAR(100),
            clearance_port VARCHAR(255),
            
            -- Vendor Assignment
            assigned_vendor_id INTEGER,
            vendor_quote FLOAT,
            vendor_notes TEXT,
            vendor_replied BOOLEAN DEFAULT FALSE,
            vendor_reply_at TIMESTAMP,
            
            -- Document Tracking
            commercial_invoice BOOLEAN DEFAULT FALSE,
            packing_list BOOLEAN DEFAULT FALSE,
            bill_of_lading BOOLEAN DEFAULT FALSE,
            certificate_of_origin BOOLEAN DEFAULT FALSE,
            
            -- Job Status
            status jobstatus DEFAULT 'draft',
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW(),
            
            -- Additional fields
            missing_info TEXT,
            additional_notes TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_jobs_email ON clearance_jobs(email_id);
        CREATE INDEX IF NOT EXISTS idx_jobs_status ON clearance_jobs(status);
        CREATE INDEX IF NOT EXISTS idx_jobs_vendor ON clearance_jobs(assigned_vendor_id);
    """)
    
    # Create email_responses table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS email_responses (
            id SERIAL PRIMARY KEY,
            email_id INTEGER REFERENCES emails(id),
            response_message_id VARCHAR(255),
            response_body TEXT,
            response_html TEXT,
            sent_at TIMESTAMP DEFAULT NOW(),
            status VARCHAR(50) DEFAULT 'sent',
            error_message TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_responses_email ON email_responses(email_id);
    """)
    
    # Create categories table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id SERIAL PRIMARY KEY,
            name VARCHAR(100) UNIQUE NOT NULL,
            description TEXT,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW()
        );
    """)
    
    # Create ai_usage_logs table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ai_usage_logs (
            id SERIAL PRIMARY KEY,
            email_id INTEGER REFERENCES emails(id),
            model_name VARCHAR(100),
            input_tokens INTEGER,
            output_tokens INTEGER,
            total_tokens INTEGER,
            cost FLOAT,
            operation_type VARCHAR(50),
            created_at TIMESTAMP DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_ai_logs_email ON ai_usage_logs(email_id);
    """)
    
    pg_conn.commit()
    print("✓ PostgreSQL schema created")


def migrate_data(sqlite_conn, pg_conn):
    """Migrate data from SQLite to PostgreSQL"""
    sqlite_cur = sqlite_conn.cursor()
    pg_cur = pg_conn.cursor()
    
    # 1. Migrate emails
    print("Migrating emails...")
    sqlite_cur.execute("SELECT * FROM emails")
    columns = [desc[0] for desc in sqlite_cur.description]
    emails = sqlite_cur.fetchall()
    
    if emails:
        # Build INSERT query
        insert_query = f"""
            INSERT INTO emails ({', '.join(columns)})
            VALUES %s
            ON CONFLICT (message_id) DO NOTHING
        """
        
        # Convert data
        email_data = []
        for row in emails:
            row_list = list(row)
            # Convert attachment_info from JSON string to dict
            if columns.index('attachment_info') < len(row_list):
                att_idx = columns.index('attachment_info')
                if row_list[att_idx]:
                    try:
                        row_list[att_idx] = json.loads(row_list[att_idx]) if isinstance(row_list[att_idx], str) else row_list[att_idx]
                    except:
                        row_list[att_idx] = None
            email_data.append(tuple(row_list))
        
        execute_values(pg_cur, insert_query, email_data)
        print(f"  ✓ Migrated {len(emails)} emails")
    
    # 2. Migrate clearance_jobs
    print("Migrating clearance jobs...")
    sqlite_cur.execute("SELECT * FROM clearance_jobs")
    columns = [desc[0] for desc in sqlite_cur.description]
    jobs = sqlite_cur.fetchall()
    
    if jobs:
        insert_query = f"""
            INSERT INTO clearance_jobs ({', '.join(columns)})
            VALUES %s
        """
        execute_values(pg_cur, insert_query, jobs)
        print(f"  ✓ Migrated {len(jobs)} clearance jobs")
    
    # 3. Migrate email_responses
    print("Migrating email responses...")
    sqlite_cur.execute("SELECT * FROM email_responses")
    columns = [desc[0] for desc in sqlite_cur.description]
    responses = sqlite_cur.fetchall()
    
    if responses:
        insert_query = f"""
            INSERT INTO email_responses ({', '.join(columns)})
            VALUES %s
        """
        execute_values(pg_cur, insert_query, responses)
        print(f"  ✓ Migrated {len(responses)} email responses")
    
    # 4. Migrate categories
    print("Migrating categories...")
    try:
        sqlite_cur.execute("SELECT * FROM categories")
        columns = [desc[0] for desc in sqlite_cur.description]
        categories = sqlite_cur.fetchall()
        
        if categories:
            insert_query = f"""
                INSERT INTO categories ({', '.join(columns)})
                VALUES %s
                ON CONFLICT (name) DO NOTHING
            """
            execute_values(pg_cur, insert_query, categories)
            print(f"  ✓ Migrated {len(categories)} categories")
    except:
        print("  - No categories table found (skipping)")
    
    # 5. Migrate ai_usage_logs
    print("Migrating AI usage logs...")
    try:
        sqlite_cur.execute("SELECT * FROM ai_usage_logs")
        columns = [desc[0] for desc in sqlite_cur.description]
        logs = sqlite_cur.fetchall()
        
        if logs:
            insert_query = f"""
                INSERT INTO ai_usage_logs ({', '.join(columns)})
                VALUES %s
            """
            execute_values(pg_cur, insert_query, logs)
            print(f"  ✓ Migrated {len(logs)} AI usage logs")
    except:
        print("  - No ai_usage_logs table found (skipping)")
    
    pg_conn.commit()
    print("\n✓ All data migrated successfully!")


def main():
    print("=" * 60)
    print("Database Migration: SQLite → PostgreSQL (Azure)")
    print("=" * 60)
    
    # Validate PostgreSQL config
    if "your-server" in POSTGRES_CONFIG["host"]:
        print("\n❌ ERROR: Please update POSTGRES_CONFIG with your Azure credentials!")
        print("   Edit this file and set:")
        print("   - host: your-server.postgres.database.azure.com")
        print("   - database: emailvendor")
        print("   - user: your admin username")
        print("   - password: your password")
        return
    
    # Connect to SQLite
    print("\n1. Connecting to SQLite...")
    try:
        sqlite_conn = sqlite3.connect(SQLITE_DB)
        print(f"   ✓ Connected to {SQLITE_DB}")
    except Exception as e:
        print(f"   ❌ Failed to connect to SQLite: {e}")
        return
    
    # Connect to PostgreSQL
    print("\n2. Connecting to PostgreSQL on Azure...")
    try:
        pg_conn = psycopg2.connect(**POSTGRES_CONFIG)
        print(f"   ✓ Connected to {POSTGRES_CONFIG['host']}")
    except Exception as e:
        print(f"   ❌ Failed to connect to PostgreSQL: {e}")
        print("   Make sure:")
        print("   - Server firewall allows your IP")
        print("   - Credentials are correct")
        print("   - Database exists")
        return
    
    # Create schema
    print("\n3. Creating PostgreSQL schema...")
    try:
        create_postgres_schema(pg_conn)
    except Exception as e:
        print(f"   ❌ Failed to create schema: {e}")
        return
    
    # Migrate data
    print("\n4. Migrating data...")
    try:
        migrate_data(sqlite_conn, pg_conn)
    except Exception as e:
        print(f"   ❌ Migration failed: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Close connections
    sqlite_conn.close()
    pg_conn.close()
    
    print("\n" + "=" * 60)
    print("✓ Migration completed successfully!")
    print("=" * 60)
    print("\nNext steps:")
    print("1. Update backend/.env with PostgreSQL connection string")
    print("2. Install psycopg2: pip install psycopg2-binary")
    print("3. Update app/models/database.py to use PostgreSQL")
    print("4. Test the application")


if __name__ == "__main__":
    main()
