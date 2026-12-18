"""Initial revision for Native Hunter.

Generate the concrete schema revision after reviewing the model metadata against
an isolated PostgreSQL database. This placeholder intentionally performs no DDL.
"""
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Do not create production objects until the generated DDL has been reviewed.
    pass


def downgrade() -> None:
    pass
