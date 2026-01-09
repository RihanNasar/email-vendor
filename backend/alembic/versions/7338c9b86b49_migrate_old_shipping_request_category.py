"""migrate_old_shipping_request_category

Revision ID: 7338c9b86b49
Revises: 8e8661abc8fd
Create Date: 2026-01-09 17:15:55.879615

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '7338c9b86b49'
down_revision = '8e8661abc8fd'
branch_labels = None
depends_on = None


def upgrade():
    """Migrate old SHIPPING_REQUEST category to FREIGHT_QUOTE"""
    print("Migrating old SHIPPING_REQUEST categories to FREIGHT_QUOTE...")
    
    # Update emails table
    op.execute("""
        UPDATE emails 
        SET category = 'FREIGHT_QUOTE'
        WHERE category = 'SHIPPING_REQUEST'
    """)
    
    print("✅ Category migration complete")


def downgrade():
    """Revert FREIGHT_QUOTE back to SHIPPING_REQUEST"""
    op.execute("""
        UPDATE emails 
        SET category = 'SHIPPING_REQUEST'
        WHERE category = 'FREIGHT_QUOTE'
    """)
