"""Add conversation grouping, explicit memory and encrypted BYOK records.

Revision ID: 0004
Revises: 0003
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    # The conversation_messages table was created by the application model
    # in some deployments and may be absent in a freshly migrated database.
    op.execute("""
    CREATE TABLE IF NOT EXISTS conversation_messages (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        telegram_id BIGINT NOT NULL REFERENCES users(telegram_id),
        feature TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    """)
    op.execute("""
    CREATE TABLE IF NOT EXISTS conversation_sessions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        telegram_id BIGINT NOT NULL REFERENCES users(telegram_id),
        feature TEXT NOT NULL,
        title TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        last_message_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    """)
    op.execute("""
    ALTER TABLE conversation_messages
      ADD COLUMN IF NOT EXISTS conversation_id UUID,
      ADD COLUMN IF NOT EXISTS chat_id BIGINT,
      ADD COLUMN IF NOT EXISTS telegram_message_id BIGINT,
      ADD COLUMN IF NOT EXISTS reply_to_message_id BIGINT,
      ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ;
    """)
    op.execute("""
    DO $
    BEGIN
      IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'conversation_messages_conversation_id_fkey'
          AND conrelid = 'conversation_messages'::regclass
      ) THEN
        ALTER TABLE conversation_messages
          ADD CONSTRAINT conversation_messages_conversation_id_fkey
          FOREIGN KEY (conversation_id) REFERENCES conversation_sessions(id);
      END IF;
    END $;
    """)
    op.execute("""
    CREATE INDEX IF NOT EXISTS idx_conversation_messages_owner_time
      ON conversation_messages (telegram_id, created_at DESC);
    CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation_time
      ON conversation_messages (conversation_id, created_at ASC);
    CREATE INDEX IF NOT EXISTS idx_conversation_messages_search
      ON conversation_messages USING GIN (to_tsvector('simple', coalesce(content, '')));
    CREATE INDEX IF NOT EXISTS idx_conversation_sessions_owner_activity
      ON conversation_sessions (telegram_id, feature, last_message_at DESC);
    """)
    op.execute("""
    CREATE TABLE IF NOT EXISTS user_memories (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        telegram_id BIGINT NOT NULL REFERENCES users(telegram_id),
        content TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT 'general',
        source_message_id UUID,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        deleted_at TIMESTAMPTZ
    );
    CREATE INDEX IF NOT EXISTS idx_user_memories_owner_updated
      ON user_memories (telegram_id, updated_at DESC)
      WHERE deleted_at IS NULL;
    """)
    op.execute("""
    CREATE TABLE IF NOT EXISTS user_preferences (
        telegram_id BIGINT PRIMARY KEY REFERENCES users(telegram_id),
        memory_enabled BOOLEAN NOT NULL DEFAULT TRUE,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    """)
    op.execute("""
    CREATE TABLE IF NOT EXISTS user_model_keys (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        telegram_id BIGINT NOT NULL REFERENCES users(telegram_id),
        provider TEXT NOT NULL CHECK (provider IN ('openrouter')),
        encrypted_key TEXT NOT NULL,
        model TEXT NOT NULL DEFAULT 'openai/gpt-4o-mini',
        active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE (telegram_id, provider)
    );
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS user_model_keys;")
    op.execute("DROP TABLE IF EXISTS user_preferences;")
    op.execute("DROP TABLE IF EXISTS user_memories;")
    op.execute("DROP INDEX IF EXISTS idx_conversation_sessions_owner_activity;")
    op.execute("DROP INDEX IF EXISTS idx_conversation_messages_search;")
    op.execute("DROP INDEX IF EXISTS idx_conversation_messages_conversation_time;")
    op.execute("DROP INDEX IF EXISTS idx_conversation_messages_owner_time;")
    op.execute("ALTER TABLE conversation_messages DROP COLUMN IF EXISTS deleted_at;")
    op.execute("ALTER TABLE conversation_messages DROP COLUMN IF EXISTS reply_to_message_id;")
    op.execute("ALTER TABLE conversation_messages DROP COLUMN IF EXISTS telegram_message_id;")
    op.execute("ALTER TABLE conversation_messages DROP COLUMN IF EXISTS chat_id;")
    op.execute("ALTER TABLE conversation_messages DROP COLUMN IF EXISTS conversation_id;")
    op.execute("DROP TABLE IF EXISTS conversation_sessions;")
