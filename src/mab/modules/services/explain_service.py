from fastapi import HTTPException
from core.bandit_manager import upi_bandit, card_bandit

def _get_bandit_by_method(method: str):
    method = method.upper()
    if method == "UPI":
        return upi_bandit
    elif method == "CARD":
        return card_bandit
    else:
        raise HTTPException(400, f"Unsupported payment method: {method}")


def get_bandit_explanation(method: str):
    manager = _get_bandit_by_method(method)
    bandit = manager.bandit

    arm_pulls = {
        bandit.arm_names[int(arm)]: int(pulls)
        for arm, pulls in bandit.arm_pulls.items()
    }

    return {
        "method": method.upper(),
        "version": int(manager.version),
        "active_pgs": manager.active_pgs,

        "model_summary": {
            "total_pulls": int(bandit.total_pulls),
            "n_arms": int(bandit.n_arms),
            "n_features": int(bandit.n_features),
            "alpha": float(bandit.alpha),
            "average_reward": float(bandit.average_reward),
        },

        "arm_pulls_distribution": arm_pulls,
    }


def get_feature_importance(method: str):
    """
    Simplified feature importance (no NumPy arrays).
    """
    manager = _get_bandit_by_method(method)
    bandit = manager.bandit

    importance = bandit.get_global_feature_importance()

    # Return only safe summary
    return {
        "most_important_feature": importance.get("most_important_feature"),
        "timestamp": importance.get("timestamp"),
    }


def get_arm_analysis(method: str, arm_id: int):
    manager = _get_bandit_by_method(method)
    bandit = manager.bandit

    if arm_id < 0 or arm_id >= bandit.n_arms:
        raise HTTPException(400, "Invalid arm ID")

    arm_name = bandit.arm_names[arm_id]
    pulls = int(bandit.arm_pulls.get(arm_id, 0))

    return {
        "arm_id": arm_id,
        "arm_name": arm_name,
        "pulls_count": pulls,
    }


def get_decision_history(method: str, limit: int = 50):
    """
    Minimal decision history without NumPy internals.
    """
    manager = _get_bandit_by_method(method)
    bandit = manager.bandit

    limit = min(limit, 100)
    recent = bandit.decision_log[-limit:]

    cleaned = []
    for d in recent:
        cleaned.append({
            "chosen_arm": int(d.get("chosen_arm")),
            "chosen_arm_name": d.get("chosen_arm_name"),
            "decision_type": d.get("decision_type"),
            "confidence": float(d.get("decision_confidence", 0)),
        })

    return {
        "method": method.upper(),
        "version": int(manager.version),
        "returned_count": len(cleaned),
        "decisions": cleaned,
    }


def export_all_explanations(method: str, filepath: str | None = None):
    """
    Export full explanations to file (NOT API response).
    """
    manager = _get_bandit_by_method(method)
    bandit = manager.bandit

    if filepath is None:
        filepath = f"{method.lower()}_bandit_explanations_v{manager.version}.json"

    success = bandit.export_explanations(filepath)
    if not success:
        raise HTTPException(500, "Failed to export explanations")

    return {
        "success": True,
        "filepath": filepath,
        "version": int(manager.version),
        "method": method.upper(),
    }
