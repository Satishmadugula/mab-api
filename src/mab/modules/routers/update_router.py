from fastapi import APIRouter, HTTPException,BackgroundTasks
from logging_config import logger
from modules.schemas.models import BanditUpdateRequest
from modules.services.update_service import handle_update

router = APIRouter()


@router.post("/v1/transactions/update-bandit")
async def update_bandit(bandit_update: BanditUpdateRequest, background_tasks: BackgroundTasks):
    """
    Update Bandit endpoint to update the bandit model after a transaction is completed.
    """
    try:
        return await handle_update(bandit_update,background_tasks)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error in /v1/transactions/update-bandit: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")
