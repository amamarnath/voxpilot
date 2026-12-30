"""Initial verified synthetic identity, preference and ticket boundaries."""

from alembic import op
import sqlalchemy as sa

revision = "0001_identity"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vp_customers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
    )
    op.create_table(
        "vp_sessions",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("subject", sa.String(32), sa.ForeignKey("vp_customers.id"), nullable=False),
        sa.Column("expires", sa.Float(), nullable=False),
    )
    op.create_index("ix_vp_sessions_subject", "vp_sessions", ["subject"])
    op.create_table(
        "vp_call_owners",
        sa.Column("customer", sa.String(32), sa.ForeignKey("vp_customers.id"), primary_key=True),
        sa.Column("call_id", sa.String(32), nullable=False, unique=True),
    )
    op.create_table(
        "vp_preferences",
        sa.Column("customer", sa.String(32), sa.ForeignKey("vp_customers.id"), primary_key=True),
        sa.Column("language", sa.String(3), nullable=False),
        sa.Column("consent_version", sa.Integer(), nullable=False),
        sa.Column("expires", sa.Float(), nullable=False),
    )
    op.create_table(
        "vp_tickets",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("call_id", sa.String(32), nullable=False, unique=True),
        sa.Column("customer", sa.String(32), sa.ForeignKey("vp_customers.id"), nullable=False),
        sa.Column("reason", sa.String(64), nullable=False),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("operator", sa.String(32), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.CheckConstraint("state IN ('queued','claimed','resolved')"),
    )
    op.create_index("ix_vp_tickets_customer", "vp_tickets", ["customer"])


def downgrade():
    for table in ["vp_tickets", "vp_preferences", "vp_call_owners", "vp_sessions", "vp_customers"]:
        op.drop_table(table)
