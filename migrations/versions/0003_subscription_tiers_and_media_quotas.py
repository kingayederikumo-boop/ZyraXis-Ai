"""Align subscription and feature constraints without rewriting quota data.

Revision ID: 0003
Revises: 0002

The production database already received the Plus-tier constraint changes
through Supabase migration add_plus_tier while Alembic remained at 0002.
This migration reconciles Alembic's schema contract with that live state and
allows the planned image_generation feature value.

IMPORTANT: feature_limits is live business configuration. Never delete,
truncate, reseed, or otherwise rewrite its rows here. Existing quota values
must survive this migration byte-for-byte.
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _drop_constraints():
    for table, name in (
        ("users", "users_tier_check"),
        ("subscriptions", "subscriptions_tier_check"),
        ("payment_events", "payment_events_tier_check"),
        ("usage_events", "usage_events_feature_check"),
        ("feature_limits", "feature_limits_tier_check"),
        ("feature_limits", "feature_limits_feature_check"),
        ("feature_limits", "feature_limits_daily_limit_check"),
    ):
        op.execute(sa.text(
            f'ALTER TABLE "{table}" DROP CONSTRAINT IF EXISTS "{name}"'
        ))


def upgrade():
    _drop_constraints()

    op.create_check_constraint(
        "users_tier_check", "users",
        "tier IN ('free', 'pro', 'plus', 'expert')",
    )
    op.create_check_constraint(
        "subscriptions_tier_check", "subscriptions",
        "tier IN ('free', 'pro', 'plus', 'expert')",
    )
    op.create_check_constraint(
        "payment_events_tier_check", "payment_events",
        "tier IN ('pro', 'plus', 'expert')",
    )
    op.create_check_constraint(
        "usage_events_feature_check", "usage_events",
        "feature IN ('chat', 'roleplay', 'uploads', 'image_generation', 'image_edit', 'video')",
    )
    op.create_check_constraint(
        "feature_limits_tier_check", "feature_limits",
        "tier IN ('free', 'pro', 'plus', 'expert')",
    )
    op.create_check_constraint(
        "feature_limits_feature_check", "feature_limits",
        "feature IN ('chat', 'roleplay', 'uploads', 'image_generation', 'image_edit', 'video')",
    )
    op.create_check_constraint(
        "feature_limits_daily_limit_check", "feature_limits",
        "daily_limit >= -1",
    )
    # Deliberately no INSERT, UPDATE, DELETE, TRUNCATE, or quota seeding.
    # The existing 20-row production quota matrix remains untouched.


def downgrade():
    # Reverting the tier/feature contract may reject data created after 0003.
    # Recreate the old checks without deleting or rewriting any rows; if
    # incompatible data exists, PostgreSQL safely rejects the downgrade.
    _drop_constraints()

    op.create_check_constraint(
        "users_tier_check", "users",
        "tier IN ('free', 'pro', 'expert')",
    )
    op.create_check_constraint(
        "subscriptions_tier_check", "subscriptions",
        "tier IN ('free', 'pro', 'expert')",
    )
    op.create_check_constraint(
        "payment_events_tier_check", "payment_events",
        "tier IN ('pro', 'expert')",
    )
    op.create_check_constraint(
        "usage_events_feature_check", "usage_events",
        "feature IN ('chat', 'roleplay', 'uploads', 'image_edit', 'video')",
    )
    op.create_check_constraint(
        "feature_limits_tier_check", "feature_limits",
        "tier IN ('free', 'pro', 'expert')",
    )
    op.create_check_constraint(
        "feature_limits_feature_check", "feature_limits",
        "feature IN ('chat', 'roleplay', 'uploads', 'image_edit', 'video')",
    )
    op.create_check_constraint(
        "feature_limits_daily_limit_check", "feature_limits",
        "daily_limit >= 0",
    )
