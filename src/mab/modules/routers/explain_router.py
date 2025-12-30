from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from logging_config import logger

from modules.services.explain_service import (
    get_bandit_explanation,
    get_feature_importance,
    get_arm_analysis,
    export_all_explanations,
    get_decision_history,
)

router = APIRouter()


@router.get("/v1/bandit/explanation")
async def bandit_explanation(
    method: str = Query(..., description="Payment method: UPI or CARD")
):
    """
    Get comprehensive explanation of the bandit model for a specific payment method.
    Example:
        /v1/bandit/explanation?method=UPI
        /v1/bandit/explanation?method=CARD
    """
    try:
        return get_bandit_explanation(method)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get bandit explanation: %s", e)
        raise HTTPException(status_code=500, detail="Failed to generate explanation")


@router.get("/v1/bandit/features")
async def feature_importance(
    method: str = Query(..., description="Payment method: UPI or CARD")
):
    """
    Get global feature importance for the selected bandit (UPI or CARD).
    """
    try:
        return get_feature_importance(method)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get feature importance: %s", e)
        raise HTTPException(status_code=500, detail="Failed to get feature importance")


@router.get("/v1/bandit/arm-analysis/{arm_id}")
async def arm_analysis(
    arm_id: int,
    method: str = Query(..., description="Payment method: UPI or CARD"),
):
    """
    Get detailed analysis of a specific arm for the selected method.
    Example:
        /v1/bandit/arm-analysis/1?method=UPI
    """
    try:
        return get_arm_analysis(method, arm_id)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get arm analysis: %s", e)
        raise HTTPException(status_code=500, detail="Failed to get arm analysis")


@router.post("/v1/bandit/export")
async def export_explanations(
    method: str = Query(..., description="Payment method: UPI or CARD"),
    filepath: Optional[str] = None,
):
    """
    Export all explanations for the given method (UPI or CARD).
    Example:
        POST /v1/bandit/export?method=UPI
    """
    try:
        return export_all_explanations(method, filepath)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to export explanations: %s", e)
        raise HTTPException(status_code=500, detail="Failed to export explanations")


@router.get("/v1/bandit/decisions")
async def decision_history(
    method: str = Query(..., description="Payment method: UPI or CARD"),
    limit: int = 50,
):
    """
    Get recent decision history for the selected bandit.
    Example:
        /v1/bandit/decisions?method=CARD
    """
    try:
        return get_decision_history(method, limit)
    except Exception as e:
        logger.error("Failed to get decision history: %s", e)
        raise HTTPException(status_code=500, detail="Failed to get decision history")
