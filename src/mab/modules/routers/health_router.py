from fastapi import APIRouter
from fastapi.responses import JSONResponse
from logging_config import logger
import shutil
import asyncio
from core.bandit_manager import upi_bandit, card_bandit
from core.config import mongo_collection_requests,redis_client
from modules.utils.utilities import initialize_pg_encoder

router = APIRouter()

# Load active PGs for both methods
pg_map = initialize_pg_encoder()

# LIVENESS PROBES
@router.get("/health")
async def health_check():
    """Lightweight health probe — used to check if app is running."""
    return {"status": "alive"}


# READINESS PROBES
@router.get("/ready")
async def readiness_probe():
    """
    Readiness probe:
    Checks Redis, MongoDB, UPI/CARD bandits, PG lists, and disk space.
    """
    redis_ok = False
    mongo_ok = False

    # Check UPI Bandit
    if upi_bandit.bandit is None:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "upi_model_not_loaded"},
        )

    if not pg_map.get("upi"):
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "no_upi_active_pgs"},
        )

    # Check CARD Bandit 
    if card_bandit.bandit is None:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "card_model_not_loaded"},
        )

    if not pg_map.get("card"):
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "no_card_active_pgs"},
        )

    # Redis Check
    try:
        redis_client.ping()
        redis_ok = True
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "redis_unreachable"},
        )

    # Mongo Check
    try:
        mongo_collection_requests.database.client.admin.command("ping")
        mongo_ok = True
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "mongo_unreachable"},
        )

    # Disk Space Check (>= 50MB)
    try:
        free_bytes = shutil.disk_usage(".").free
        if free_bytes < 50 * 1024 * 1024:
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "reason": "low_disk_space"},
            )
    except Exception as e:
        logger.warning("Disk check failed: %s", e)

    # READY 
    return {
        "status": "ready",
        "redis_connected": redis_ok,
        "mongo_connected": mongo_ok,
        "upi_model": {
            "loaded": upi_bandit.bandit is not None,
            "version": upi_bandit.version,
            "active_pgs_count": len(upi_bandit.active_pgs),
            "total_pulls": upi_bandit.bandit.total_pulls,
            "average_reward": upi_bandit.bandit.average_reward if upi_bandit.bandit else 0,
        },
        "card_model": {
            "loaded": card_bandit.bandit is not None,
            "version": card_bandit.version,
            "active_pgs_count": len(card_bandit.active_pgs),
            "total_pulls": card_bandit.bandit.total_pulls,
            "average_reward": card_bandit.bandit.average_reward if card_bandit.bandit else 0,
        },
    }
