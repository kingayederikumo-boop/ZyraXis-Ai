"""
Command router for the Telegram worker.

Handles /start, /help, /menu, /usage, /premium, /chat, /roleplay,
/exitroleplay, /analyze, /admin, /premiumadd, /premiumremove,
/starbalance, /stars, plus orchestrated commands (/image, /search,
/code, /video) validated here and executed through the Orchestrator by
the worker.
"""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup

from app.config import Config
from app.database.session import SessionLocal
from app.gateway.auth import AuthService
from app.gateway.guard import Gatekeeper
from app.database.models import ConversationMessage, UserMemory, UserPreference
from datetime import datetime, timezone
from sqlalchemy import func, or_

auth = AuthService()
gate = Gatekeeper()

# Special marker returned by cmd_starbalance when the caller is an admin.
# The worker detects this and performs the async getMyStarBalance call.
STAR_BALANCE_MARKER = "__ZYRAXIS_STAR_BALANCE__"


def _bar(pct: int) -> str:
    filled = min(10, max(0, pct // 10))
    return "█" * filled + "░" * (10 - filled)


def main_reply_keyboard():
    return ReplyKeyboardMarkup(
        [
            ["💬 Chat", "🎭 Roleplay"],
            ["📄 Analyze File", "🖼 Image Studio"],
            ["🔍 Web Search", "📊 Usage"],
            ["🕘 History", "👑 Premium"],
            ["⚙️ Settings"],
        ],
        resize_keyboard=True,
        is_persistent=True,
        one_time_keyboard=False,
    )


def cmd_start(telegram_id: str, first_name: str = None, args: str = ""):
    auth.get_or_create_user(telegram_id)
    name = f" {first_name}" if first_name else ""
    return f"👋 Hey{name}! I'm ZyraXis AI.\n\nHow can I assist you today?", main_reply_keyboard()


def cmd_help(telegram_id: str, first_name: str = None, args: str = ""):
    text = (
        "*ZyraXis AI — Commands*\n\n"
        "/chat — Start a conversation\n"
        "/roleplay — Enter roleplay mode\n"
        "/exitroleplay — Leave roleplay mode\n"
        "/analyze — How to analyze a file (just send one)\n"
        "/image <description> — Generate an image\n"
        "/video <description> — Generate a video\n"
        "/search <question> — Web search\n"
        "/code <request> — Coding assistant\n"
        "/usage — View today's usage\n"
        "/history <words> — Search saved messages\n"
        "/remember <fact> — Save a memory\n"
        "/memories — List saved memories\n"
        "/forget <memory_id> — Delete a saved memory\n"
        "/memoryoff or /memoryon — Toggle memory retrieval\n"
        "/premium — View subscription plans\n"
        "/menu — Open the main menu\n"
    )
    return text, None


def cmd_menu(telegram_id: str, first_name: str = None, args: str = ""):
    keyboard = [
        [InlineKeyboardButton("💬 Chat with AI", callback_data="menu:chat"),
         InlineKeyboardButton("🎭 Roleplay", callback_data="menu:roleplay")],
        [InlineKeyboardButton("📄 Analyze File", callback_data="menu:file"),
         InlineKeyboardButton("🖼 Generate Image", callback_data="menu:image")],
        [InlineKeyboardButton("🎥 Generate Video", callback_data="menu:video"),
         InlineKeyboardButton("🔍 Web Search", callback_data="menu:search")],
        [InlineKeyboardButton("📊 Usage", callback_data="menu:usage"),
         InlineKeyboardButton("👑 Premium", callback_data="menu:premium")],
        [InlineKeyboardButton("⚙️ Settings", callback_data="menu:settings")],
    ]
    return "Choose an option using the menu below.", main_reply_keyboard()


def cmd_usage(telegram_id: str, first_name: str = None, args: str = ""):
    user = auth.get_or_create_user(telegram_id)
    tier = user.tier

    remaining = gate.remaining(int(telegram_id), tier, "chat")
    limit = gate._limit(tier, "chat")
    used = limit - remaining
    ai_pct = int(used / limit * 100) if limit else 0

    text = (
        f"*Today's Usage* ({tier.upper()})\n\n"
        f"AI Chat\n{_bar(ai_pct)} {min(100, ai_pct)}%\n\n"
        f"Use /premium to see what upgrading unlocks."
    )
    return text, None


def cmd_premium(telegram_id: str, first_name: str = None, args: str = ""):
    text = (
        "*ZyraXis Premium*\n\n"
        "*Pro* — 200 ⭐\n"
        "Better reasoning, better web search, video generation, faster responses.\n\n"
        "*Plus* — 500 ⭐\n"
        "Everything in Pro, plus advanced reasoning, advanced web search, "
        "basic Coding Assistant and Research Mode, early access to selected features.\n\n"
        "*Expert* — 1100 ⭐\n"
        "Full Coding Assistant, Advanced Research Mode, best available reasoning, "
        "highest priority, unlimited roleplay (fair use)."
    )
    keyboard = [
        [InlineKeyboardButton("Upgrade to Pro — 200⭐", callback_data="upgrade:pro")],
        [InlineKeyboardButton("Upgrade to Plus — 500⭐", callback_data="upgrade:plus")],
        [InlineKeyboardButton("Upgrade to Expert — 1100⭐", callback_data="upgrade:expert")],
    ]
    return text, InlineKeyboardMarkup(keyboard)


def cmd_chat(telegram_id: str, first_name: str = None, args: str = ""):
    auth.set_mode(telegram_id, "chat")
    return "Chat mode. Just send me anything.", None


def cmd_roleplay(telegram_id: str, first_name: str = None, args: str = ""):
    auth.set_mode(telegram_id, "roleplay")
    return "Roleplay mode. Describe a scenario or character to begin.", None


def cmd_exit_roleplay(telegram_id: str, first_name: str = None, args: str = ""):
    auth.set_mode(telegram_id, "chat")
    return "Back to normal chat.", None


def cmd_image_check(telegram_id: str, first_name: str = None, args: str = ""):
    """Validates only - real generation runs through the Orchestrator."""
    if not args.strip():
        return "Usage: /image a description of what you want to see", None
    return None  # None = valid, hand off to orchestrator as feature=image


def cmd_search_check(telegram_id: str, first_name: str = None, args: str = ""):
    if not args.strip():
        return "Usage: /search your question", None
    return None


def cmd_code_check(telegram_id: str, first_name: str = None, args: str = ""):
    if not args.strip():
        return "Usage: /code what you want help with", None
    return None


def cmd_video_check(telegram_id: str, first_name: str = None, args: str = ""):
    if not args.strip():
        return "Usage: /video a description of the video you want", None
    return None


def cmd_analyze(telegram_id: str, first_name: str = None, args: str = ""):
    """No standalone action - analysis is triggered by uploading a document
    (see process_document in the worker). This just tells the user how."""
    return (
        "Send me a file (PDF, DOCX, TXT, CSV, JSON, or code) and I'll "
        "analyze it. Add a caption with your question if you have one - "
        "otherwise I'll summarize it."
    ), None


def cmd_image_prompt(telegram_id: str, first_name: str = None, args: str = ""):
    return "Send /image followed by a description, e.g. /image a cat astronaut on the moon", None


def cmd_video_prompt(telegram_id: str, first_name: str = None, args: str = ""):
    return "Send /video followed by a description, e.g. /video a golden retriever running on a beach", None


def cmd_search_prompt(telegram_id: str, first_name: str = None, args: str = ""):
    return "Send /search followed by your question, e.g. /search latest news on the Mars rover", None


def cmd_history(telegram_id: str, first_name: str = None, args: str = ""):
    query = args.strip()
    if len(query) < 2:
        return "Usage: /history words to find", None
    db = SessionLocal()
    try:
        rows = db.query(ConversationMessage).filter(
            ConversationMessage.telegram_id == int(telegram_id),
            ConversationMessage.deleted_at.is_(None),
            or_(
                func.to_tsvector("simple", func.coalesce(ConversationMessage.content, "")).op("@@")(
                    func.plainto_tsquery("simple", query)
                ),
                ConversationMessage.content.ilike("%" + query + "%"),
            ),
        ).order_by(ConversationMessage.created_at.desc()).limit(5).all()
        if not rows:
            return "No saved messages matched that search.", None
        lines = ["Search results"]
        for row in rows:
            stamp = row.created_at.strftime("%Y-%m-%d %H:%M") if row.created_at else "Unknown date"
            snippet = row.content[:160].replace("*", "").replace("_", "").replace("[", "").replace("]", "")
            lines.append(row.feature + " - " + stamp + "\n" + snippet)
        return "\n\n".join(lines), None
    finally:
        db.close()


def cmd_remember(telegram_id: str, first_name: str = None, args: str = ""):
    content = args.strip()
    if len(content) < 2 or len(content) > 1200:
        return "Usage: /remember a fact you want ZyraXis to retain (max 1200 characters).", None
    db = SessionLocal()
    try:
        db.add(UserMemory(telegram_id=int(telegram_id), content=content, category="general"))
        db.commit()
        return "Saved. I'll use this as reference context in relevant future chats.", None
    finally:
        db.close()


def cmd_memories(telegram_id: str, first_name: str = None, args: str = ""):
    db = SessionLocal()
    try:
        rows = db.query(UserMemory).filter(
            UserMemory.telegram_id == int(telegram_id),
            UserMemory.deleted_at.is_(None),
        ).order_by(UserMemory.updated_at.desc()).limit(8).all()
        if not rows:
            return "You have no saved memories.", None
        lines = ["Saved memories (use /forget followed by the full ID to delete one)"]
        for row in rows:
            lines.append(str(row.id) + "\n" + row.content[:140])
        return "\n\n".join(lines), None
    finally:
        db.close()


def cmd_forget(telegram_id: str, first_name: str = None, args: str = ""):
    from uuid import UUID
    try:
        memory_id = UUID(args.strip())
    except Exception:
        return "Usage: /forget the-full-memory-id-from-memories", None
    db = SessionLocal()
    try:
        row = db.query(UserMemory).filter(
            UserMemory.id == memory_id,
            UserMemory.telegram_id == int(telegram_id),
            UserMemory.deleted_at.is_(None),
        ).first()
        if not row:
            return "Memory not found.", None
        row.deleted_at = datetime.now(timezone.utc)
        db.commit()
        return "Memory deleted.", None
    finally:
        db.close()


def _set_memory_enabled(telegram_id: str, enabled: bool):
    db = SessionLocal()
    try:
        pref = db.query(UserPreference).filter(UserPreference.telegram_id == int(telegram_id)).first()
        if not pref:
            db.add(UserPreference(telegram_id=int(telegram_id), memory_enabled=enabled))
        else:
            pref.memory_enabled = enabled
            pref.updated_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()


def cmd_memoryoff(telegram_id: str, first_name: str = None, args: str = ""):
    _set_memory_enabled(telegram_id, False)
    return "Memory retrieval is off. Your saved memories remain stored until you delete them.", None


def cmd_memoryon(telegram_id: str, first_name: str = None, args: str = ""):
    _set_memory_enabled(telegram_id, True)
    return "Memory retrieval is on.", None


def cmd_admin(telegram_id: str, first_name: str = None, args: str = ""):
    if not auth.is_admin(telegram_id):
        return "Not authorized.", None

    db = SessionLocal()
    try:
        total = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        by_tier = db.execute("SELECT tier, COUNT(*) FROM users GROUP BY tier").fetchall()
        # FIX: username is now actually captured (see telegram_consumer_v2.py) -
        # list users by @handle instead of forcing another raw-ID lookup
        # every time you need to identify who's who.
        users = db.execute(
            "SELECT telegram_id, username, tier FROM users ORDER BY first_seen ASC"
        ).fetchall()
    finally:
        db.close()

    tier_lines = "\n".join(f"  {tier}: {count}" for tier, count in by_tier)

    user_lines = "\n".join(
        f"  {'@' + uname if uname else 'no username'} — {tid} — {tier}"
        for tid, uname, tier in users
    )

    return (
        f"*Admin*\n\n"
        f"Total users: {total}\n{tier_lines}\n\n"
        f"*Users*\n{user_lines}"
    ), None


def cmd_premium_add(telegram_id: str, first_name: str = None, args: str = ""):
    """Manual tier grant. This is the practical stopgap for paid tiers
    until the real Stars payment flow is fully verified - not a placeholder,
    this is genuinely how you'd support a user who paid you outside the bot."""
    if not auth.is_admin(telegram_id):
        return "Not authorized.", None

    parts = args.strip().split()
    if len(parts) != 2 or parts[1] not in Config.VALID_TIERS:
        return "Usage: /premiumadd <telegram_id> <free|pro|plus|expert>", None

    target_id, tier = parts
    auth.get_or_create_user(target_id)
    auth.set_tier(target_id, tier)
    return f"Set {target_id} to {tier}.", None


def cmd_premium_remove(telegram_id: str, first_name: str = None, args: str = ""):
    if not auth.is_admin(telegram_id):
        return "Not authorized.", None

    target_id = args.strip()
    if not target_id:
        return "Usage: /premiumremove <telegram_id>", None

    auth.get_or_create_user(target_id)
    auth.set_tier(target_id, "free")
    return f"Set {target_id} to free.", None


def cmd_starbalance(telegram_id: str, first_name: str = None, args: str = ""):
    """Admin-only. Returns a marker that the worker turns into a live
    getMyStarBalance call (the Bot API method is async)."""
    if not auth.is_admin(telegram_id):
        return "Not authorized.", None
    return STAR_BALANCE_MARKER, None


def cmd_history_prompt(telegram_id: str, first_name: str = None, args: str = ""):
    return "Use /history followed by words or a phrase to search your saved messages.", None


def cmd_settings(telegram_id: str, first_name: str = None, args: str = ""):
    return "Open the ZyraXis Mini App using the bot's menu button to manage your account, memory and model settings.", None


COMMANDS = {
    "/start": cmd_start,
    "/help": cmd_help,
    "/menu": cmd_menu,
    "/usage": cmd_usage,
    "/history": cmd_history,
    "/remember": cmd_remember,
    "/memories": cmd_memories,
    "/forget": cmd_forget,
    "/memoryoff": cmd_memoryoff,
    "/memoryon": cmd_memoryon,
    "/premium": cmd_premium,
    "/chat": cmd_chat,
    "/roleplay": cmd_roleplay,
    "/exitroleplay": cmd_exit_roleplay,
    "/analyze": cmd_analyze,
    "/admin": cmd_admin,
    "/premiumadd": cmd_premium_add,
    "/premiumremove": cmd_premium_remove,
    "/starbalance": cmd_starbalance,
    "/stars": cmd_starbalance,
}

# Needs a real AI call + quota check. Maps command -> (feature, validator).
ORCHESTRATED_COMMANDS = {
    "/image": ("image", cmd_image_check),
    "/search": ("search", cmd_search_check),
    "/code": ("code", cmd_code_check),
    "/video": ("video", cmd_video_check),
}

# Menu buttons carry no argument text (the user just tapped, didn't type),
# so these can't hand off to the Orchestrator directly - they either set a
# mode (chat/roleplay) or tell the user how to invoke the real command.
# menu:settings has nothing built behind it yet, deliberately unmapped.
CALLBACK_COMMANDS = {
    "menu:usage": cmd_usage,
    "menu:premium": cmd_premium,
    "menu:chat": cmd_chat,
    "menu:roleplay": cmd_roleplay,
    "menu:file": cmd_analyze,
    "menu:image": cmd_image_prompt,
    "menu:video": cmd_video_prompt,
    "menu:search": cmd_search_prompt,
}


def dispatch(text: str, telegram_id: str, first_name: str = None):
    """Returns:
    ("canned", reply_text, reply_markup) - a direct reply, no AI call
    ("invalid", error_text) - orchestrated command called with bad/missing args
    ("orchestrate", feature, args) - hand off to the Orchestrator
    None - not a known command
    """
    button_routes = {
        "💬 Chat": cmd_chat,
        "🎭 Roleplay": cmd_roleplay,
        "📄 Analyze File": cmd_analyze,
        "🖼 Image Studio": cmd_image_prompt,
        "🔍 Web Search": cmd_search_prompt,
        "📊 Usage": cmd_usage,
        "🕘 History": cmd_history_prompt,
        "👑 Premium": cmd_premium,
        "⚙️ Settings": cmd_settings,
    }
    selected = text.strip()
    if selected in button_routes:
        reply_text, reply_markup = button_routes[selected](
            telegram_id, first_name=first_name, args=""
        )
        return ("canned", reply_text, reply_markup)

    parts = text.strip().split(maxsplit=1)
    command = parts[0].split("@")[0].lower()
    args = parts[1] if len(parts) > 1 else ""

    if command in COMMANDS:
        reply_text, reply_markup = COMMANDS[command](telegram_id, first_name=first_name, args=args)
        return ("canned", reply_text, reply_markup)

    if command in ORCHESTRATED_COMMANDS:
        feature, validator = ORCHESTRATED_COMMANDS[command]
        result = validator(telegram_id, first_name=first_name, args=args)
        if result is not None:
            error_text, _ = result
            return ("invalid", error_text)
        return ("orchestrate", feature, args)

    return None
