"""Small JSON file storage (no database server)."""
import json, os, time
import config

PATH = "data.json"
CACHE_LIMIT = 1000  # how many recent incoming messages to remember

try:
    with open(PATH) as f:
        data = json.load(f)
except FileNotFoundError:
    data = {}
data.setdefault("settings", {})
data.setdefault("users", {})
data.setdefault("cache", {})

def save():
    with open(PATH + ".tmp", "w") as f:
        json.dump(data, f)
    os.replace(PATH + ".tmp", PATH)

async def settings():
    return {**config.DEFAULTS, **data["settings"]}

async def set_setting(key, value):
    data["settings"][key] = value
    save()

# ---- auto-reply cooldown ----
def seconds_since_reply(uid):
    last = data["users"].get(str(uid), {}).get("last_reply")
    return None if last is None else time.time() - last

async def mark_replied(uid):
    data["users"].setdefault(str(uid), {})["last_reply"] = time.time()
    save()

# ---- people you already replied to: the bot never auto-replies to them ----
def is_approved(uid):
    return bool(data["users"].get(str(uid), {}).get("approved"))

async def approve(uid):
    data["users"].setdefault(str(uid), {})["approved"] = True
    save()

# ---- message cache (Telegram doesn't tell us what was deleted, so we remember) ----
def cache_put(chat_id, message_id, entry):
    cache = data["cache"]
    key = f"{chat_id}:{message_id}"
    cache.pop(key, None)
    cache[key] = entry
    while len(cache) > CACHE_LIMIT:
        cache.pop(next(iter(cache)))
    save()

def cache_pop(chat_id, message_id):
    entry = data["cache"].pop(f"{chat_id}:{message_id}", None)
    if entry:
        save()
    return entry
