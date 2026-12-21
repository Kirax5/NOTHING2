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
    "warn_text": "Send the new warning message.\nYou can use {name} {owner} {warns} {max}",
    "block_text": "Send the new goodbye message (sent right after the last warning).\nYou can use {name} {owner} {max}",
    "max_warns": "Send the number of warnings (1-20).",
    "approve": "Send the user ID to allow (never warned).",
    "unblock": "Send the user ID to unblock and reset.",
}

async def menu():
    s = await db.settings()
    rows = [("✏️ Warning message", "warn_text"), ("👋 Goodbye message", "block_text"),
            (f"🔢 Max warns: {s['max_warns']}", "max_warns"),
            ("✅ Allow user", "approve"), ("♻️ Unblock user", "unblock"),
            ("🟢 Guard ON" if s["enabled"] else "🔴 Guard OFF", "toggle"),
            ("👀 Preview", "preview")]
    return InlineKeyboardMarkup(inline_keyboard=[[Btn(text=t, callback_data=d)] for t, d in rows])

def fill(template, name, owner, warns, maximum):
    for key, val in {"name": html.escape(name), "owner": html.escape(owner),
                     "warns": warns, "max": maximum}.items():
        template = template.replace("{%s}" % key, str(val))
    return template

@admin.message(Command("start", "settings"))
async def start(m: Message):
    waiting.pop(m.from_user.id, None)
    await m.answer("⚙️ Chat guard settings", reply_markup=await menu())

@admin.callback_query(F.data.regexp(r"^(ok|no):\d+$"))
async def decide(q: CallbackQuery):
    action, uid = q.data.split(":")
    if action == "ok":
        await db.approve(int(uid))
        result = "✅ Approved"
    else:
        await db.block(int(uid))
        result = "🚫 Blocked: new messages will be deleted"
    await q.message.edit_text(f"{result}\nUser ID: <code>{uid}</code>", reply_markup=q.message.reply_markup)
    await q.answer(result)

def choice(uid):
    return InlineKeyboardMarkup(inline_keyboard=[[
        Btn(text="✅ Approve", callback_data=f"ok:{uid}"),
        Btn(text="🚫 Block", callback_data=f"no:{uid}")]])

def limit_choice(uid):
    return InlineKeyboardMarkup(inline_keyboard=[[
        Btn(text="♻️ Unblock", callback_data=f"ub:{uid}"),
        Btn(text="🙈 Ignore", callback_data=f"ig:{uid}")]])

@admin.callback_query(F.data.regexp(r"^(ub|ig):\d+$"))
async def limit_decision(q: CallbackQuery):
    action, uid = q.data.split(":")
    if action == "ub":
        await db.reset(int(uid))
        result = "♻️ Unblocked (warnings reset)"
    else:
        result = "🙈 Ignored: user stays blocked"
    await q.message.edit_text(f"{result}\nUser ID: <code>{uid}</code>", reply_markup=None)
    await q.answer(result)

async def remove(bot, m):
    try:
        await bot.delete_business_messages(m.business_connection_id, [m.message_id])
    except Exception:
        logging.exception("Delete failed: allow message deletion in Chat Automation")

@admin.callback_query()
async def buttons(q: CallbackQuery):
    s = await db.settings()
    if q.data == "toggle":
        await db.set_setting("enabled", not s["enabled"])
        await q.message.edit_reply_markup(reply_markup=await menu())
    elif q.data == "preview":
        for key in ("warn_text", "block_text"):
            await q.message.answer(fill(s[key], "Friend", q.from_user.first_name, 1, s["max_warns"]))
    elif q.data in PROMPTS:
        waiting[q.from_user.id] = q.data
        await q.message.answer(PROMPTS[q.data], parse_mode=None)
    await q.answer()

@admin.message(F.text)
async def receive(m: Message):
    key = waiting.get(m.from_user.id)
    if not key:
        return await m.answer("Use /settings")
    if key in ("warn_text", "block_text"):
        await db.set_setting(key, m.html_text)
    else:
        if not m.text.isdecimal():
            return await m.answer("Numbers only.")
        n = int(m.text)
        if key == "max_warns":
            if not 1 <= n <= 20:
                return await m.answer("Choose 1-20.")
            await db.set_setting(key, n)
        elif key == "approve":
            await db.approve(n)
        else:
            await db.reset(n)
    waiting.pop(m.from_user.id)
    await m.answer("✅ Saved", reply_markup=await menu())

@business.business_message()
async def guard(m: Message, bot: Bot):
    conn = await bot.get_business_connection(m.business_connection_id)
    if conn.user.id != config.OWNER_ID or not conn.is_enabled:
        return  # ignore anyone else who connects this bot
    if m.sender_business_bot or not m.from_user:
        return
    if m.from_user.id == config.OWNER_ID:
        if not getattr(m, "is_from_offline", False):
            await db.approve(m.chat.id)  # you replied yourself, so allow them
        return
    user = m.from_user
    if user.is_bot or user.id == 777000:
        return
    async with locks[user.id]:
        s, data = await db.settings(), await db.get_user(user.id)
        if not s["enabled"] or data.get("approved"):
            return
        if data.get("blocked"):
            return await remove(bot, m)
        warns = await db.add_warn(user.id)
        limit = warns >= s["max_warns"]
        owner_name = conn.user.first_name
        try:
            await bot.send_message(m.chat.id, fill(s["warn_text"], user.first_name, owner_name,
                                   warns, s["max_warns"]), business_connection_id=conn.id)
            if limit:  # last warning sent, now the goodbye message
                await bot.send_message(m.chat.id, fill(s["block_text"], user.first_name, owner_name,
                                       warns, s["max_warns"]), business_connection_id=conn.id)
        except Exception:
            logging.exception("Reply failed: allow replying in Chat Automation")
        if limit:
            await db.block(user.id)  # blocked automatically on the last warn
        try:
            if limit:
                await bot.send_message(config.OWNER_ID,
                    f"⚠️ <b>{html.escape(user.full_name)}</b> (<code>{user.id}</code>) reached the "
                    f"warning limit ({warns}/{s['max_warns']}) and was blocked.\n\n"
                    "Do you want to unblock or ignore?", reply_markup=limit_choice(user.id))
            elif warns == 1:
                await bot.send_message(config.OWNER_ID,
                    f"📩 New user. Approve or block?\n{html.escape(user.full_name)} (<code>{user.id}</code>)",
                    reply_markup=choice(user.id))
        except Exception:
            logging.exception("Send /start to your bot first")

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
