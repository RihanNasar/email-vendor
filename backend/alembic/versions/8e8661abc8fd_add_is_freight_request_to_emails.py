"""add_is_freight_request_to_emails

Revision ID: 8e8661abc8fd
Revises: rename_to_clearance_jobs
Create Date: 2026-01-09 17:07:29.679211

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '8e8661abc8fd'
down_revision = 'rename_to_clearance_jobs'
branch_labels = None
depends_on = None


def upgrade():
    """Add is_freight_request column to emails table"""
    print("Adding is_freight_request column to emails table...")
    
    # Add the column (nullable initially)
    op.add_column('emails', sa.Column('is_freight_request', sa.Boolean(), nullable=True))
    
    # Set default value for existing records
    op.execute("UPDATE emails SET is_freight_request = false WHERE is_freight_request IS NULL")
    
    # Make it NOT NULL with default
    op.alter_column('emails', 'is_freight_request', nullable=False, server_default='false')
    
    print("✅ is_freight_request column added successfully")


def downgrade():
    """Remove is_freight_request column from emails table"""
    op.drop_column('emails', 'is_freight_request')
