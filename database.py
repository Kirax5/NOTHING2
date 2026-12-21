"""Small JSON file storage (no database server)."""
import json, os
import config

PATH = "data.json"
try:
    with open(PATH) as f:
        data = json.load(f)
except FileNotFoundError:
    data = {"settings": {}, "users": {}}

def save():
    with open(PATH + ".tmp", "w") as f:
        json.dump(data, f)
    os.replace(PATH + ".tmp", PATH)

async def settings():
    return {**config.DEFAULTS, **data["settings"]}

async def set_setting(key, value):
    data["settings"][key] = value
    save()

async def get_user(uid):
    return data["users"].get(str(uid), {})

async def add_warn(uid):
    user = data["users"].setdefault(str(uid), {})
    user["warns"] = user.get("warns", 0) + 1
    save()
    return user["warns"]

async def approve(uid):
    data["users"][str(uid)] = {"approved": True, "blocked": False, "warns": 0}
    save()

async def block(uid):
    data["users"].setdefault(str(uid), {}).update(blocked=True, approved=False)
    save()

async def reset(uid):
    data["users"].pop(str(uid), None)
    save()
