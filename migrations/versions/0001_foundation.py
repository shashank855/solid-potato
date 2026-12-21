"""Establish the initial migration baseline.

Domain tables are introduced by their owning milestones. This baseline keeps
database versioning in place before the first domain schema is added.
"""

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the initial schema baseline."""


def downgrade() -> None:
    """Remove the empty initial schema baseline."""
