"""Opt-in managed password credentials and login throttling."""

from alembic import op
import sqlalchemy as sa

revision = "0002_credentials"
down_revision = "0001_identity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vp_credentials",
        sa.Column("subject", sa.String(32), sa.ForeignKey("vp_customers.id"), primary_key=True),
        sa.Column("salt", sa.String(32), nullable=False),
        sa.Column("password_hash", sa.String(64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "vp_login_limits",
        sa.Column("key", sa.String(40), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("until", sa.Float(), nullable=False),
    )


def downgrade():
    op.drop_table("vp_login_limits")
    op.drop_table("vp_credentials")
