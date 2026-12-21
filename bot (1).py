import asyncio, html, logging
from collections import defaultdict
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton as Btn, InlineKeyboardMarkup, Message
import config, database as db

logging.basicConfig(level=logging.INFO)
admin = Router()
admin.message.filter(F.from_user.id == config.OWNER_ID)          # owner only
admin.callback_query.filter(F.from_user.id == config.OWNER_ID)   # owner only
business = Router()
locks = defaultdict(asyncio.Lock)
waiting = {}  # what the owner is currently editing

PROMPTS = {
    "reply_text": "Send the new auto-reply message.\nYou can use {name} {owner}",
    "reset": "Send the user ID to reset (the bot treats them as brand new: replies once, then deletes).",
}

# media types we can re-send when a message gets deleted
MEDIA = ("photo", "video", "animation", "voice", "video_note", "audio", "document", "sticker")
NO_CAPTION = ("video_note", "sticker")

async def menu():
    s = await db.settings()
    rows = [("✏️ Auto-reply message", "reply_text"),
            ("📨 Forward deleted: ON" if s["forward_deleted"] else "📨 Forward deleted: OFF", "toggle_fwd"),
            ("🟢 Auto-reply ON" if s["enabled"] else "🔴 Auto-reply OFF", "toggle"),
            ("♻️ Reset a person", "reset"),
            ("👀 Preview", "preview")]
    return InlineKeyboardMarkup(inline_keyboard=[[Btn(text=t, callback_data=d)] for t, d in rows])

def fill(template, name, owner):
    for key, val in {"name": html.escape(name), "owner": html.escape(owner)}.items():
        template = template.replace("{%s}" % key, val)
    return template

@admin.message(Command("start", "settings"))
async def start(m: Message):
    waiting.pop(m.from_user.id, None)
    await m.answer("⚙️ Chat guard settings", reply_markup=await menu())

@admin.callback_query()
async def buttons(q: CallbackQuery):
    s = await db.settings()
    if q.data == "toggle":
        await db.set_setting("enabled", not s["enabled"])
        await q.message.edit_reply_markup(reply_markup=await menu())
    elif q.data == "toggle_fwd":
        await db.set_setting("forward_deleted", not s["forward_deleted"])
        await q.message.edit_reply_markup(reply_markup=await menu())
    elif q.data == "preview":
        await q.message.answer(fill(s["reply_text"], "Friend", q.from_user.first_name))
    elif q.data in PROMPTS:
        waiting[q.from_user.id] = q.data
        await q.message.answer(PROMPTS[q.data], parse_mode=None)
    await q.answer()

@admin.message(F.text)
async def receive(m: Message):
    key = waiting.get(m.from_user.id)
    if not key:
        return await m.answer("Use /settings")
    if key == "reset":
        if not m.text.isdecimal():
            return await m.answer("Send the numeric user ID.")
        db.reset(int(m.text))
    else:
        await db.set_setting(key, m.html_text)
    waiting.pop(m.from_user.id)
    await m.answer("✅ Saved", reply_markup=await menu())

# ---------- remember incoming messages so deleted ones can be forwarded ----------
def remember(m: Message):
    entry = {"name": m.from_user.full_name, "uid": m.from_user.id, "date": m.date.isoformat(),
             "text": m.html_text if m.text else (m.html_text if m.caption else None)}
    for kind in MEDIA:
        obj = getattr(m, kind)
        if obj:
            entry["kind"] = kind
            entry["file_id"] = obj[-1].file_id if kind == "photo" else obj.file_id
            break
    if entry["text"] or "kind" in entry:
        db.cache_put(m.chat.id, m.message_id, entry)

async def is_owner_conn(bot, conn_id):
    conn = await bot.get_business_connection(conn_id)
    return conn if conn.user.id == config.OWNER_ID and conn.is_enabled else None

@business.business_message()
async def incoming(m: Message, bot: Bot):
    conn = await is_owner_conn(bot, m.business_connection_id)
    if not conn or m.sender_business_bot or not m.from_user:
        return
    if m.from_user.id == config.OWNER_ID:
        if not getattr(m, "is_from_offline", False):
            await db.approve(m.chat.id)  # you replied yourself, so the bot stays silent for this person from now on
            logging.info("You wrote to %s, so the bot is now silent for them (use Reset to undo)", m.chat.id)
        return
    user = m.from_user
    if user.is_bot or user.id == 777000:
        return
    remember(m)
    async with locks[user.id]:
        s = await db.settings()
        if not s["enabled"] or db.is_approved(user.id):
            logging.info("Skipping %s (auto-reply off or you already replied to them)", user.id)
            return
        if db.has_replied(user.id):
            return await remove(bot, m)  # already got the one reply: delete everything else
        try:
            await bot.send_message(m.chat.id, fill(s["reply_text"], user.first_name, conn.user.first_name),
                                   business_connection_id=conn.id)
            await db.mark_replied(user.id)
        except Exception:
            logging.exception("Reply failed: allow replying in Chat Automation")

@business.edited_business_message()
async def edited(m: Message, bot: Bot):
    if m.from_user and m.from_user.id != config.OWNER_ID and not m.from_user.is_bot:
        if await is_owner_conn(bot, m.business_connection_id):
            remember(m)  # keep the latest version

async def forward_entry(bot, e):
    """Send a deleted message to you with a 'Forwarded from <name>' tag."""
    tag = f'Forwarded from <a href="tg://user?id={e["uid"]}">{html.escape(e["name"])}</a>'
    text = e["text"] or ""
    try:
        if "kind" not in e:
            await bot.send_message(config.OWNER_ID, f"{tag}\n{text}"[:4096])
        else:
            send = getattr(bot, "send_" + e["kind"])
            caption = f"{tag}\n{text}" if text else tag
            if e["kind"] in NO_CAPTION or len(caption) > 1024:
                await bot.send_message(config.OWNER_ID, tag)
                extra = {"caption": text} if text and len(text) <= 1024 and e["kind"] not in NO_CAPTION else {}
            else:
                extra = {"caption": caption}
            await send(config.OWNER_ID, e["file_id"], **extra)
    except Exception:
        logging.exception("Could not forward deleted message. Send /start to your bot first")

warned = {"delete": False}

async def tell_owner_once(bot, text):
    if warned["delete"]:
        return
    warned["delete"] = True
    try:
        await bot.send_message(config.OWNER_ID, text)
    except Exception:
        logging.exception("Could not message owner")

async def remove(bot, m):
    """Delete the person's message from your chat (and send it to you first if forwarding is on)."""
    s = await db.settings()
    try:
        conn = await bot.get_business_connection(m.business_connection_id)
        if conn.rights is not None and not conn.rights.can_delete_all_messages:
            return await tell_owner_once(bot,
                "⚠️ I can't delete messages yet.\nOpen Telegram > Settings > Business > Chatbots > your bot "
                "and turn on <b>Delete received messages</b>.")
    except Exception:
        logging.exception("Could not check bot permissions")
    e = db.cache_pop(m.chat.id, m.message_id)  # take it out so it isn't forwarded twice
    if e and s["forward_deleted"]:
        await forward_entry(bot, e)
    try:
        await bot.delete_business_messages(m.business_connection_id, [m.message_id])
    except Exception as err:
        logging.exception("Delete failed")
        await tell_owner_once(bot, f"⚠️ Delete failed: {html.escape(str(err))}\nCheck that <b>Delete received messages</b> "
                                   "is on for the bot in Telegram > Settings > Business > Chatbots.")

@business.deleted_business_messages()
async def deleted(event, bot: Bot):
    s = await db.settings()
    if not await is_owner_conn(bot, event.business_connection_id):
        return
    for mid in event.message_ids:
        e = db.cache_pop(event.chat.id, mid)
        if e and s["forward_deleted"]:
            await forward_entry(bot, e)

async def main():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="OK"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", config.PORT).start()
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher()
    dp.include_routers(admin, business)
    await bot.delete_webhook()
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())

if __name__ == "__main__":
    asyncio.run(main())
