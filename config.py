import os

# Fill these in Render's Environment tab (recommended) or replace the defaults here.
BOT_TOKEN = os.getenv("BOT_TOKEN", "")            # from @BotFather
OWNER_ID = int(os.getenv("OWNER_ID", "0"))        # your numeric Telegram ID
PORT = int(os.getenv("PORT", "10000"))

# Starting values only. Change them later inside the bot with /settings
DEFAULTS = {
    "warn_text": "{name}, {owner} is unavailable 😉\nPlease wait for a reply.\n"
                 "You will be blocked after {max} warns! Warning {warns}/{max} 😏",
    "block_text": "Ehm...! That was your Last warn, Bye Bye see you LOL",
    "max_warns": 3,
    "enabled": True,
}
