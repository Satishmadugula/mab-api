import json
import asyncio
from core.config import redis_client, mongo_uri, mongo_db_name, mongo_coll_pg_info,tls_ca_file,tls_cert_key_file
from modules.integrations.connections import ConnectionManager
from logging_config import logger

REDIS_KEY = "pg_info:active"

async def initial_mongotoredis_sync(collection_pg_info):
    logger.info("[SYNC] Performing initial Mongo -> Redis sync")

    cursor = collection_pg_info.find({})
    async for doc in cursor:
        merchant = doc.get("merchantNumber")
        if not merchant:
            continue

        active = {
            key: value for key, value in doc.items()
            if isinstance(value, dict) and value.get("status") == "Active"
        }

        if active:
            redis_client.set(REDIS_KEY, json.dumps(active))
            logger.info(f"[SYNC] Initial Redis set -> {list(active.keys())}")


async def sync_pg_info():
    logger.info("[SYNC] Starting Mongo -> Redis PG_INFO sync....")

    manager = ConnectionManager(
        mongo_uri=mongo_uri,
        redis_host=None,
    )
    # Create client in THIS loop
    client = manager.create_mongo_client(tls_cert_key_file, tls_ca_file)
    if not client:
        raise RuntimeError("Failed to create Mongo client")

    db = client[mongo_db_name]
    collection_pg_info = db[mongo_coll_pg_info]

    await initial_mongotoredis_sync(collection_pg_info)

    while True:
        try:
            async with collection_pg_info.watch(full_document="updateLookup") as stream:
                async for change in stream:
                    doc = change.get("fullDocument")
                    if not doc:
                        continue

                    merchant = doc.get("merchantNumber")
                    if not merchant:
                        continue

                    active = {
                        key: value for key, value in doc.items()
                        if isinstance(value, dict) and value.get("status") == "Active"
                    }

                    redis_client.set(REDIS_KEY, json.dumps(active))
                    logger.info(f"[SYNC] Redis updated -> active_pgs={list(active.keys())}")

        except Exception as e:
            logger.exception("[SYNC] Change stream error, retrying in 5s: %s", e)
            await asyncio.sleep(3)


# if __name__ == "__main__":
#     try:
#         asyncio.run(sync_pg_info())
#     except KeyboardInterrupt:
#         logger.info("[SYNC] Worker stopped manually")
#     except Exception as e:
#         logger.exception("[SYNC] Worker crashed: %s", e)

