"""Resolve a premium user's encrypted OpenRouter key for one request."""
from app.config import Config
from app.database.session import SessionLocal
from app.database.models import User, UserModelKey
from app.services.secret_store import decrypt_secret


def resolve_user_key(telegram_id: int):
    if not Config.BYOK_ENABLED:
        return None
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_id == int(telegram_id)).first()
        if not user or user.status != "active" or user.deleted_at is not None or user.tier == "free":
            return None
        row = db.query(UserModelKey).filter(
            UserModelKey.telegram_id == int(telegram_id),
            UserModelKey.provider == "openrouter",
            UserModelKey.active.is_(True),
        ).first()
        if not row:
            return None
        return {"api_key": decrypt_secret(row.encrypted_key), "model": row.model}
    finally:
        db.close()
