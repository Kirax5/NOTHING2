import os

# Fill these in Render's Environment tab (recommended) or replace the defaults here.
BOT_TOKEN = os.getenv("BOT_TOKEN", "")            # from @BotFather
OWNER_ID = int(os.getenv("OWNER_ID", "0"))        # your numeric Telegram ID
MONGO_URL = os.getenv("MONGO_URL", "")
PORT = int(os.getenv("PORT", "10000"))

# Starting values only. Change them later inside the bot with /settings
DEFAULTS = {
    "warn_text": "{name}, {owner} is unavailable 😉\nPlease wait for a reply.\n"
                 "You will be blocked after {max} warns! Warning {warns}/{max} 😏",
    "block_text": "{name}, you crossed {max} warnings. Blocked 🚫",
    "max_warns": 3,
    "enabled": True,
}
