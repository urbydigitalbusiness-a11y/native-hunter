"""Initial database schema for Native Hunter.

This is the bootstrap revision. Keep it immutable after it has been applied;
subsequent schema changes must be represented by new Alembic revisions.
"""
from alembic import op

from app.models import Base  # noqa: F401 - ensures all model tables are registered

revision = "d9020c5dc68c"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Base.metadata is scoped to native_hunter; no objects in public are touched.
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    # Drops only the tables registered in the native_hunter metadata.
    Base.metadata.drop_all(bind=op.get_bind(), checkfirst=True)
