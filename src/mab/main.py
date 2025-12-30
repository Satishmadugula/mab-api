from fastapi import FastAPI
from logging_config import logger
import asyncio
# from mongo2redis_sync import sync_pg_info
from modules.services.mongo2redis_sync import sync_pg_info

from modules.routers.predict_router import router as predict_router
from modules.routers.update_router import router as update_router
from modules.routers.explain_router import router as explain_router
from modules.routers.health_router import router as health_router
from core.config import (
    redis_client,
    mongo_collection_requests,
)
from modules.utils.utilities import get_context
from core.bandit_manager import upi_bandit, card_bandit


app = FastAPI()

startup_checks = {
    "redis": False,
    "mongo": False,
}
features = None

@app.on_event("startup")
async def startup_event():
    global startup_checks, features

    logger.info("Starting application")

    # REDIS CHECK
    if redis_client:
        try:
            redis_client.ping()
            startup_checks["redis"] = True
            logger.info("Redis connection verified")
        except Exception as e:
            startup_checks["redis"] = False
            logger.error("Redis check failed: %s", e)
    else:
        startup_checks["redis"] = False
        logger.warning("Redis client not initialized")

    # MONGO CHECK
    try:
        mongo_collection_requests.database.client.admin.command("ping")
        startup_checks["mongo"] = True
        logger.info("Mongo connection verified")
    except Exception as e:
        startup_checks["mongo"] = False
        logger.error("Mongo check failed: %s", e)

    # FEATURES
    try:
        features = get_context()
        logger.info("Features initialized")
    except Exception as e:
        logger.error("Feature initialization failed: %s", e)

    # BANDITS (already loaded)
    logger.info(
        "Bandits ready | UPI v%s | CARD v%s",
        upi_bandit.version,
        card_bandit.version,
    )

    # START MONGO → REDIS SYNC WORKER
    try:
        asyncio.create_task(sync_pg_info())
        logger.info("Mongo -> Redis sync worker started")
    except Exception as e:
        logger.error("Failed to start Mongo -> Redis sync worker: %s", e)


    logger.info("Startup completed")


app.include_router(predict_router)
app.include_router(update_router)
app.include_router(explain_router)
app.include_router(health_router)
