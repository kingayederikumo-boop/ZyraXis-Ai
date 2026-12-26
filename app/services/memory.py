"""Small, explicit persistent-memory service.

V1 memory is user-managed: only records explicitly saved by the user are
retrieved. Automatic extraction is intentionally not enabled yet.
"""
from app.database.session import SessionLocal
from app.database.models import UserMemory, UserPreference


class MemoryService:
    def enabled(self, telegram_id: int) -> bool:
        db = SessionLocal()
        try:
            pref = db.query(UserPreference).filter(
                UserPreference.telegram_id == int(telegram_id)
            ).first()
            return pref.memory_enabled if pref else True
        finally:
            db.close()

    def relevant(self, telegram_id: int, query: str, limit: int = 5) -> list[str]:
        if not self.enabled(telegram_id):
            return []
        words = {w.lower().strip(".,!?;:()[]{}") for w in query.split() if len(w) > 2}
        db = SessionLocal()
        try:
            rows = (
                db.query(UserMemory)
                .filter(
                    UserMemory.telegram_id == int(telegram_id),
                    UserMemory.deleted_at.is_(None),
                )
                .order_by(UserMemory.updated_at.desc())
                .limit(50)
                .all()
            )
            if not words:
                return [r.content for r in rows[:limit]]
            ranked = []
            for row in rows:
                body = row.content.lower()
                score = sum(1 for word in words if word in body)
                if score:
                    ranked.append((score, row.updated_at, row.content))
            ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
            return [item[2] for item in ranked[:limit]]
        finally:
            db.close()


memory_service = MemoryService()
