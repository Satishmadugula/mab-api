from fastapi import APIRouter, HTTPException,BackgroundTasks
from logging_config import logger
from modules.schemas.models import Transaction
from modules.services.predict_service import handle_prediction

router = APIRouter()

@router.post("/v1/transactions/pg-selection")
async def predict_gateway(transaction: Transaction, background_tasks: BackgroundTasks):
    """
    Predict Gateway endpoint.
    Uses LinUCB bandit for UPI transactions and returns explainable output.
    """
    try:
        return await handle_prediction(transaction,background_tasks)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error in /v1/transactions/pg-selection: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")
    