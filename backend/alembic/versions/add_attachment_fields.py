"""add attachment fields to emails table

Revision ID: add_attachment_fields
Revises: 
Create Date: 2024-01-15

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSON


# revision identifiers, used by Alembic.
revision = 'add_attachment_fields'
down_revision = None  # Update this to your latest migration ID
branch_labels = None
depends_on = None


def upgrade():
    # Add attachment_count column
    op.add_column('emails', sa.Column('attachment_count', sa.Integer(), nullable=True))
    
    # Add attachment_info column
    op.add_column('emails', sa.Column('attachment_info', JSON, nullable=True))
    
    # Set default values for existing records
    op.execute("UPDATE emails SET attachment_count = 0 WHERE attachment_count IS NULL")
    
    # Make attachment_count NOT NULL after setting defaults
    op.alter_column('emails', 'attachment_count', nullable=False, server_default='0')


def downgrade():
    op.drop_column('emails', 'attachment_info')
    op.drop_column('emails', 'attachment_count')
