"""Rename shipment_sessions to clearance_jobs and add missing freight/customs fields

Revision ID: rename_to_clearance_jobs
Revises: 
Create Date: 2026-01-09

This migration:
1. Renames shipment_sessions table to clearance_jobs
2. Adds missing freight forwarding and customs clearance fields
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSON

# revision identifiers, used by Alembic.
revision = 'rename_to_clearance_jobs'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    """Rename table and add missing fields"""
    
    print("Step 1: Renaming shipment_sessions to clearance_jobs...")
    op.rename_table('shipment_sessions', 'clearance_jobs')
    
    print("Step 2: Adding missing freight forwarding fields...")
    
    # NOTE: These fields ALREADY EXIST and should NOT be added:
    # - bill_of_lading, booking_number, hs_code, reference_number, tracking_number, service_type
    # - package_description, package_weight, package_dimensions, package_value
    # - pickup_date, delivery_date
    
    # Add ONLY the 12 missing fields
    with op.batch_alter_table('clearance_jobs', schema=None) as batch_op:
        # Freight fields (NEW)
        batch_op.add_column(sa.Column('transport_mode', sa.String(50), nullable=True))
        batch_op.add_column(sa.Column('incoterm', sa.String(20), nullable=True))
        batch_op.add_column(sa.Column('shipment_date', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('estimated_arrival_date', sa.DateTime(), nullable=True))
        
        # Cargo fields (NEW - these are in addition to existing package_* fields)
        batch_op.add_column(sa.Column('cargo_description', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('cargo_weight', sa.String(50), nullable=True))
        batch_op.add_column(sa.Column('cargo_dimensions', sa.String(100), nullable=True))
        batch_op.add_column(sa.Column('cargo_value', sa.String(50), nullable=True))
        
        # Customs fields (NEW)
        batch_op.add_column(sa.Column('customs_status', sa.String(50), nullable=True))
        batch_op.add_column(sa.Column('duties_paid', sa.Boolean(), nullable=True, server_default='false'))
        batch_op.add_column(sa.Column('bond_required', sa.Boolean(), nullable=True, server_default='false'))
        batch_op.add_column(sa.Column('required_documents', JSON, nullable=True))
    
    print("Step 3: Migrating data from package_* to cargo_* and pickup/delivery to shipment dates...")
    
    # Migrate data from old columns to new columns
    op.execute("""
        UPDATE clearance_jobs 
        SET 
            cargo_description = package_description,
            cargo_weight = package_weight,
            cargo_dimensions = package_dimensions,
            cargo_value = package_value,
            shipment_date = pickup_date,
            estimated_arrival_date = delivery_date
    """)
    
    print("Step 4: Creating indexes...")
    
    # Create indexes for important reference fields
    op.create_index('ix_clearance_jobs_transport_mode', 'clearance_jobs', ['transport_mode'])
    op.create_index('ix_clearance_jobs_customs_status', 'clearance_jobs', ['customs_status'])
    
    print("✅ Migration complete!")
    print("\nAdded 12 new fields:")
    print("  - transport_mode, incoterm")
    print("  - shipment_date, estimated_arrival_date")
    print("  - cargo_description, cargo_weight, cargo_dimensions, cargo_value")
    print("  - customs_status, duties_paid, bond_required, required_documents")
    print("\nMigrated existing data:")
    print("  - package_* → cargo_*")
    print("  - pickup_date → shipment_date")
    print("  - delivery_date → estimated_arrival_date")


def downgrade():
    """Rollback: rename back to shipment_sessions and remove added fields"""
    
    print("Rolling back migration...")
    
    # Drop indexes
    op.drop_index('ix_clearance_jobs_bill_of_lading', 'clearance_jobs')
    op.drop_index('ix_clearance_jobs_customs_status', 'clearance_jobs')
    op.drop_index('ix_clearance_jobs_transport_mode', 'clearance_jobs')
    
    # Drop added columns
    with op.batch_alter_table('clearance_jobs', schema=None) as batch_op:
        batch_op.drop_column('bill_of_lading')
        batch_op.drop_column('required_documents')
        batch_op.drop_column('bond_required')
        batch_op.drop_column('duties_paid')
        batch_op.drop_column('customs_status')
        batch_op.drop_column('cargo_value')
        batch_op.drop_column('cargo_dimensions')
        batch_op.drop_column('cargo_weight')
        batch_op.drop_column('cargo_description')
        batch_op.drop_column('estimated_arrival_date')
        batch_op.drop_column('shipment_date')
        batch_op.drop_column('incoterm')
        batch_op.drop_column('transport_mode')
    
    # Rename table back
    op.rename_table('clearance_jobs', 'shipment_sessions')
    
    print("✅ Rollback complete!")
