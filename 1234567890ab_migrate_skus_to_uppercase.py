"""migrate skus to uppercase

Revision ID: 1234567890ab
Revises: <previous_revision_id>
Create Date: 2023-10-27 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '1234567890ab'
down_revision = '<previous_revision_id>'
branch_labels = None
depends_on = None

def upgrade() -> None:
    # 1. Perform a simple data transformation using raw SQL
    # This is highly efficient for large datasets
    op.execute("UPDATE products SET sku = UPPER(sku)")
    
    # 2. Example of more complex logic: Conditional updates
    # op.execute("UPDATE sales SET total_amount = 0 WHERE total_amount IS NULL")

def downgrade() -> None:
    # Data migrations are often difficult to reverse. 
    # If the original case matters, you would have needed to store 
    # the original values in a temporary column.
    pass