import os

# Fill these in Render's Environment tab (recommended) or replace the defaults here.
BOT_TOKEN = os.getenv("BOT_TOKEN", "")            # from @BotFather
OWNER_ID = int(os.getenv("OWNER_ID", "0"))        # your numeric Telegram ID
PORT = int(os.getenv("PORT", "10000"))

# Starting values only. Change them later inside the bot with /settings
DEFAULTS = {
    "reply_text": "{name}, {owner} is unavailable 😉\n"
                  "To talk with you, you gotta level up and get some rizz first "
                  "to talk to me until you're mute",
    "enabled": True,            # auto-reply on/off
    "forward_deleted": True,    # forward deleted messages to you on/off
}
