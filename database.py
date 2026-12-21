from pymongo import AsyncMongoClient, ReturnDocument
import config

db = AsyncMongoClient(config.MONGO_URL)["chatguard"]

async def settings():
    saved = await db.settings.find_one({"_id": "main"}) or {}
    return {**config.DEFAULTS, **saved}

async def set_setting(key, value):
    await db.settings.update_one({"_id": "main"}, {"$set": {key: value}}, upsert=True)

async def get_user(uid):
    return await db.users.find_one({"_id": uid}) or {}

async def add_warn(uid):
    doc = await db.users.find_one_and_update(
        {"_id": uid}, {"$inc": {"warns": 1}}, upsert=True,
        return_document=ReturnDocument.AFTER)
    return doc["warns"]

async def approve(uid):
    await db.users.update_one({"_id": uid}, {"$set": {"approved": True, "blocked": False, "warns": 0}}, upsert=True)

async def block(uid):
    await db.users.update_one({"_id": uid}, {"$set": {"blocked": True, "approved": False}}, upsert=True)

async def reset(uid):
    await db.users.delete_one({"_id": uid})
