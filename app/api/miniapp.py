"""Authenticated Mini App API for history, memory and BYOK settings.

Telegram initData is validated server-side. All ownership is derived from
the signed ZyraXis session; request bodies never choose a Telegram user ID.
"""
import base64
import hashlib
import hmac
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_

from app.config import Config
from app.database.session import SessionLocal
from app.database.models import (
    ConversationMessage, ConversationSession, User, UserMemory,
    UserModelKey, UserPreference, FeatureLimit, UsageEvent,
)
from app.gateway.auth import AuthService
from app.services.secret_store import encrypt_secret, SecretStoreUnavailable

router = APIRouter(prefix="/api/miniapp", tags=["miniapp"])
auth_service = AuthService()
MODEL_RE = re.compile(r"^[a-zA-Z0-9._-]+/[a-zA-Z0-9._:/-]+$")


class SessionExchange(BaseModel):
    init_data: str = Field(min_length=1, max_length=8192)


class MemoryCreate(BaseModel):
    content: str = Field(min_length=1, max_length=1200)
    category: str = Field(default="general", min_length=1, max_length=40)


class MemoryUpdate(BaseModel):
    content: str = Field(min_length=1, max_length=1200)
    category: str = Field(default="general", min_length=1, max_length=40)


class MemorySetting(BaseModel):
    enabled: bool


class BYOKUpdate(BaseModel):
    provider: str = Field(default="openrouter", min_length=1, max_length=30)
    api_key: str = Field(min_length=20, max_length=500)
    model: str = Field(default="openai/gpt-4o-mini", min_length=3, max_length=120)


class MiniAppMessage(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    feature: str = Field(default="chat", min_length=1, max_length=30)


class MiniAppImageRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _session_secret() -> bytes:
    secret = Config.MINIAPP_SESSION_SECRET
    if not secret or len(secret) < 32:
        raise HTTPException(status_code=503, detail="Mini App sessions are not configured")
    return secret.encode("utf-8")


def _issue_session(telegram_id: int) -> str:
    now = int(time.time())
    payload = _b64(json.dumps({
        "sub": str(telegram_id),
        "iat": now,
        "exp": now + 1800,
    }, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(_session_secret(), payload.encode("ascii"), hashlib.sha256).digest()
    return payload + "." + _b64(signature)


def _read_session(token: str) -> int:
    try:
        payload_part, signature_part = token.split(".", 1)
        expected = hmac.new(
            _session_secret(), payload_part.encode("ascii"), hashlib.sha256
        ).digest()
        supplied = base64.urlsafe_b64decode(signature_part + "=" * (-len(signature_part) % 4))
        if not hmac.compare_digest(expected, supplied):
            raise ValueError("signature")
        payload_bytes = base64.urlsafe_b64decode(payload_part + "=" * (-len(payload_part) % 4))
        payload = json.loads(payload_bytes.decode("utf-8"))
        if int(payload["exp"]) < int(time.time()):
            raise ValueError("expired")
        telegram_id = int(payload["sub"])
        if telegram_id <= 0:
            raise ValueError("subject")
        return telegram_id
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session") from exc


def _verify_telegram_init_data(init_data: str) -> dict:
    if not Config.TELEGRAM_BOT_TOKEN:
        raise HTTPException(status_code=503, detail="Telegram authentication is not configured")
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
        if len({key for key, _ in pairs}) != len(pairs):
            raise ValueError("duplicate fields")
        fields = dict(pairs)
        received_hash = fields.pop("hash", None)
        if not received_hash or not re.fullmatch(r"[0-9a-f]{64}", received_hash):
            raise ValueError("missing hash")
        check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
        secret_key = hmac.new(
            b"WebAppData", Config.TELEGRAM_BOT_TOKEN.encode("utf-8"), hashlib.sha256
        ).digest()
        calculated = hmac.new(secret_key, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calculated, received_hash):
            raise ValueError("bad signature")
        auth_date = int(fields["auth_date"])
        now = int(time.time())
        if auth_date > now + 60 or now - auth_date > 600:
            raise ValueError("stale auth data")
        user = json.loads(fields["user"])
        telegram_id = int(user["id"])
        if telegram_id <= 0:
            raise ValueError("invalid user")
        return {"telegram_id": telegram_id, "username": user.get("username")}
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired Telegram initData") from exc


def current_telegram_id(authorization: str = Header(default="")) -> int:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer session required")
    telegram_id = _read_session(authorization[7:].strip())
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_id == telegram_id).first()
        if not user or user.status != "active" or user.deleted_at is not None:
            raise HTTPException(status_code=403, detail="Account is not active")
        return telegram_id
    finally:
        db.close()


def _require_premium(telegram_id: int) -> User:
    if not Config.BYOK_ENABLED:
        raise HTTPException(status_code=503, detail="BYOK is not enabled yet")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_id == telegram_id).first()
        if not user or user.status != "active" or user.deleted_at is not None or user.tier not in {"pro", "plus", "expert"}:
            raise HTTPException(status_code=403, detail="BYOK is available to premium users")
        return user
    finally:
        db.close()


@router.post("/session")
def exchange_session(body: SessionExchange):
    verified = _verify_telegram_init_data(body.init_data)
    user = auth_service.get_or_create_user(
        verified["telegram_id"], username=verified.get("username")
    )
    if user.status != "active" or user.deleted_at is not None:
        raise HTTPException(status_code=403, detail="Account is not active")
    return {
        "access_token": _issue_session(verified["telegram_id"]),
        "token_type": "bearer",
        "expires_in": 1800,
    }


@router.get("/profile")
def get_profile(telegram_id: int = Depends(current_telegram_id)):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_id == telegram_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return {"username": user.username, "tier": user.tier, "status": user.status}
    finally:
        db.close()


@router.get("/history/search")
def search_history(
    q: str = Query(min_length=2, max_length=160),
    feature: str | None = Query(default=None, max_length=40),
    after: datetime | None = Query(default=None),
    before: datetime | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=5000),
    telegram_id: int = Depends(current_telegram_id),
):
    db = SessionLocal()
    try:
        query = db.query(ConversationMessage).filter(
            ConversationMessage.telegram_id == telegram_id,
            ConversationMessage.deleted_at.is_(None),
            or_(
                func.to_tsvector("simple", func.coalesce(ConversationMessage.content, "")).op("@@")(
                    func.plainto_tsquery("simple", q)
                ),
                ConversationMessage.content.ilike(f"%{q}%"),
            ),
        )
        if feature:
            query = query.filter(ConversationMessage.feature == feature)
        if after:
            query = query.filter(ConversationMessage.created_at >= after)
        if before:
            query = query.filter(ConversationMessage.created_at <= before)
        rows = query.order_by(ConversationMessage.created_at.desc()).offset(offset).limit(limit).all()
        return {
            "items": [{
                "id": str(row.id),
                "conversation_id": str(row.conversation_id) if row.conversation_id else None,
                "feature": row.feature,
                "role": row.role,
                "snippet": row.content[:500],
                "created_at": row.created_at.isoformat() if row.created_at else None,
            } for row in rows],
            "limit": limit,
            "offset": offset,
        }
    finally:
        db.close()


@router.get("/history/conversations")
def list_conversations(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=5000),
    telegram_id: int = Depends(current_telegram_id),
):
    db = SessionLocal()
    try:
        rows = db.query(ConversationSession).filter(
            ConversationSession.telegram_id == telegram_id,
        ).order_by(ConversationSession.last_message_at.desc()).offset(offset).limit(limit).all()
        return {"items": [{
            "id": str(row.id),
            "feature": row.feature,
            "title": row.title,
            "last_message_at": row.last_message_at.isoformat() if row.last_message_at else None,
        } for row in rows]}
    finally:
        db.close()


@router.get("/history/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    telegram_id: int = Depends(current_telegram_id),
):
    db = SessionLocal()
    try:
        session = db.query(ConversationSession).filter(
            ConversationSession.id == conversation_id,
            ConversationSession.telegram_id == telegram_id,
        ).first()
        if not session:
            raise HTTPException(status_code=404, detail="Conversation not found")
        rows = db.query(ConversationMessage).filter(
            ConversationMessage.telegram_id == telegram_id,
            ConversationMessage.conversation_id == session.id,
            ConversationMessage.deleted_at.is_(None),
        ).order_by(ConversationMessage.created_at.asc()).limit(500).all()
        return {
            "id": str(session.id),
            "feature": session.feature,
            "title": session.title,
            "messages": [{
                "id": str(row.id),
                "role": row.role,
                "content": row.content,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            } for row in rows],
        }
    finally:
        db.close()


@router.get("/history/messages/{message_id}/context")
def get_message_context(
    message_id: str,
    telegram_id: int = Depends(current_telegram_id),
):
    from datetime import timedelta

    db = SessionLocal()
    try:
        target = db.query(ConversationMessage).filter(
            ConversationMessage.id == message_id,
            ConversationMessage.telegram_id == telegram_id,
            ConversationMessage.deleted_at.is_(None),
        ).first()
        if not target:
            raise HTTPException(status_code=404, detail="Message not found")
        query = db.query(ConversationMessage).filter(
            ConversationMessage.telegram_id == telegram_id,
            ConversationMessage.feature == target.feature,
            ConversationMessage.deleted_at.is_(None),
        )
        if target.conversation_id:
            query = query.filter(ConversationMessage.conversation_id == target.conversation_id)
        else:
            query = query.filter(
                ConversationMessage.created_at >= target.created_at - timedelta(minutes=15),
                ConversationMessage.created_at <= target.created_at + timedelta(minutes=15),
            )
        rows = query.order_by(ConversationMessage.created_at.asc()).limit(100).all()
        return {
            "feature": target.feature,
            "messages": [{
                "id": str(row.id),
                "role": row.role,
                "content": row.content,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            } for row in rows],
        }
    finally:
        db.close()


@router.post("/messages")
def send_miniapp_message(
    body: MiniAppMessage,
    telegram_id: int = Depends(current_telegram_id),
):
    from app.orchestrator.router import Orchestrator

    allowed = {"chat", "roleplay", "code", "search"}
    if body.feature not in allowed:
        raise HTTPException(status_code=400, detail="Unsupported Mini App chat feature")
    result = Orchestrator().handle_message(
        str(telegram_id), body.text, feature=body.feature
    )
    return result


@router.get("/memory")
def list_memories(telegram_id: int = Depends(current_telegram_id)):
    db = SessionLocal()
    try:
        pref = db.query(UserPreference).filter(
            UserPreference.telegram_id == telegram_id
        ).first()
        rows = db.query(UserMemory).filter(
            UserMemory.telegram_id == telegram_id,
            UserMemory.deleted_at.is_(None),
        ).order_by(UserMemory.updated_at.desc()).limit(200).all()
        return {
            "enabled": pref.memory_enabled if pref else True,
            "items": [{
                "id": str(row.id),
                "content": row.content,
                "category": row.category,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            } for row in rows],
        }
    finally:
        db.close()


@router.post("/memory")
def create_memory(body: MemoryCreate, telegram_id: int = Depends(current_telegram_id)):
    db = SessionLocal()
    try:
        pref = db.query(UserPreference).filter(
            UserPreference.telegram_id == telegram_id
        ).first()
        if pref and not pref.memory_enabled:
            raise HTTPException(status_code=409, detail="Memory is disabled")
        row = UserMemory(telegram_id=telegram_id, content=body.content.strip(), category=body.category)
        db.add(row)
        db.commit()
        db.refresh(row)
        return {"id": str(row.id), "content": row.content, "category": row.category}
    finally:
        db.close()


@router.put("/memory/{memory_id}")
def update_memory(
    memory_id: str,
    body: MemoryUpdate,
    telegram_id: int = Depends(current_telegram_id),
):
    db = SessionLocal()
    try:
        row = db.query(UserMemory).filter(
            UserMemory.id == memory_id,
            UserMemory.telegram_id == telegram_id,
            UserMemory.deleted_at.is_(None),
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="Memory not found")
        row.content = body.content.strip()
        row.category = body.category
        row.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {"ok": True}
    finally:
        db.close()


@router.delete("/memory/{memory_id}")
def delete_memory(memory_id: str, telegram_id: int = Depends(current_telegram_id)):
    db = SessionLocal()
    try:
        row = db.query(UserMemory).filter(
            UserMemory.id == memory_id,
            UserMemory.telegram_id == telegram_id,
            UserMemory.deleted_at.is_(None),
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="Memory not found")
        row.deleted_at = datetime.now(timezone.utc)
        db.commit()
        return {"ok": True}
    finally:
        db.close()


@router.put("/memory-settings")
def update_memory_settings(
    body: MemorySetting,
    telegram_id: int = Depends(current_telegram_id),
):
    db = SessionLocal()
    try:
        pref = db.query(UserPreference).filter(
            UserPreference.telegram_id == telegram_id
        ).first()
        if not pref:
            pref = UserPreference(telegram_id=telegram_id, memory_enabled=body.enabled)
            db.add(pref)
        else:
            pref.memory_enabled = body.enabled
        db.commit()
        return {"enabled": body.enabled}
    finally:
        db.close()


@router.delete("/memory")
def clear_memories(telegram_id: int = Depends(current_telegram_id)):
    from datetime import datetime, timezone
    db = SessionLocal()
    try:
        db.query(UserMemory).filter(
            UserMemory.telegram_id == telegram_id,
            UserMemory.deleted_at.is_(None),
        ).update({"deleted_at": datetime.now(timezone.utc)}, synchronize_session=False)
        db.commit()
        return {"ok": True}
    finally:
        db.close()


@router.get("/byok")
def get_byok(telegram_id: int = Depends(current_telegram_id)):
    _require_premium(telegram_id)
    db = SessionLocal()
    try:
        row = db.query(UserModelKey).filter(
            UserModelKey.telegram_id == telegram_id,
            UserModelKey.provider == "openrouter",
            UserModelKey.active.is_(True),
        ).first()
        return {
            "configured": bool(row),
            "provider": row.provider if row else None,
            "model": row.model if row else None,
            "masked_key": "Configured" if row else None,
        }
    finally:
        db.close()


@router.put("/byok")
def save_byok(body: BYOKUpdate, telegram_id: int = Depends(current_telegram_id)):
    _require_premium(telegram_id)
    if body.provider != "openrouter":
        raise HTTPException(status_code=400, detail="Only OpenRouter keys are supported currently")
    if not MODEL_RE.fullmatch(body.model):
        raise HTTPException(status_code=400, detail="Invalid model identifier")
    try:
        encrypted = encrypt_secret(body.api_key.strip())
    except SecretStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    db = SessionLocal()
    try:
        row = db.query(UserModelKey).filter(
            UserModelKey.telegram_id == telegram_id,
            UserModelKey.provider == "openrouter",
        ).first()
        if row:
            row.encrypted_key = encrypted
            row.model = body.model
            row.active = True
            row.updated_at = datetime.now(timezone.utc)
        else:
            row = UserModelKey(
                telegram_id=telegram_id,
                provider="openrouter",
                encrypted_key=encrypted,
                model=body.model,
                active=True,
            )
            db.add(row)
        db.commit()
        return {"configured": True, "provider": "openrouter", "model": body.model}
    finally:
        db.close()


@router.delete("/byok")
def delete_byok(telegram_id: int = Depends(current_telegram_id)):
    # Revocation must remain available even after a user downgrades.
    db = SessionLocal()
    try:
        db.query(UserModelKey).filter(
            UserModelKey.telegram_id == telegram_id,
            UserModelKey.provider == "openrouter",
        ).delete(synchronize_session=False)
        db.commit()
        return {"configured": False}
    finally:
        db.close()



@router.get("/usage")
def get_usage(telegram_id: int = Depends(current_telegram_id)):
    """Return today's server-recorded usage and the active tier's DB limits."""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_id == telegram_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        # Match Gatekeeper's server-local daily reset boundary exactly.
        today_start = datetime.combine(datetime.now().date(), datetime.min.time())
        features = {
            "chat": "AI replies",
            "image_edit": "Image generations and edits",
            "uploads": "File uploads",
        }
        limits = {
            row.feature: row.daily_limit
            for row in db.query(FeatureLimit).filter(
                FeatureLimit.tier == user.tier,
                FeatureLimit.feature.in_(list(features)),
            ).all()
        }
        items = []
        for feature, label in features.items():
            used = db.query(func.count(UsageEvent.id)).filter(
                UsageEvent.telegram_id == telegram_id,
                UsageEvent.feature == feature,
                UsageEvent.created_at >= today_start,
            ).scalar() or 0
            limit = limits.get(feature, 0)
            items.append({
                "feature": feature,
                "label": label,
                "used": int(used),
                "limit": int(limit),
                "unlimited": limit < 0,
                "remaining": None if limit < 0 else max(0, int(limit) - int(used)),
            })
        return {"tier": user.tier, "items": items}
    finally:
        db.close()


@router.get("/plans")
def get_plans(telegram_id: int = Depends(current_telegram_id)):
    """Return approved tier positioning and server-owned Stars prices."""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_id == telegram_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        names = {"free": "Free", "pro": "Pro", "plus": "Plus", "expert": "Expert"}
        return {
            "current_tier": user.tier,
            "plans": [
                {
                    "tier": tier,
                    "name": names[tier],
                    "price_stars": Config.TIER_PRICE_STARS.get(tier, 0),
                }
                for tier in ("free", "pro", "plus", "expert")
            ],
        }
    finally:
        db.close()



@router.post("/image")
def generate_miniapp_image(
    body: MiniAppImageRequest,
    telegram_id: int = Depends(current_telegram_id),
):
    """Generate an image through the existing server-side image provider.

    The orchestrator owns quota checks and usage recording; the provider key
    never leaves the backend.
    """
    from app.orchestrator.router import Orchestrator

    return Orchestrator().handle_message(
        str(telegram_id), body.prompt, feature="image"
    )
