from typing import Any, Dict
import asyncio
from core.bandit_manager import upi_bandit, card_bandit
from logging_config import logger
from modules.utils.utilities import insert_to_mongo, get_context, insert_to_redis,initialize_pg_encoder
from modules.utils.predict_utilities import extract_required_fields
from fastapi import HTTPException, BackgroundTasks
from core.config import redis_client
from modules.schemas.models import Transaction

async def handle_prediction(transaction: Transaction, background_tasks: BackgroundTasks) -> Dict[str, Any]:
    message = transaction.message
    payment_method = message.get("paymentMethod", "").upper()

    mongo_doc = {
        "Request_Body": message,
        "Chosen_PG": None,
        "Explanation": None,
    }
    pg_map = await initialize_pg_encoder()

    if payment_method in ("UPI", "CARD"):
        response, chosen_pg, explanation = _handle_transaction_by_method(message, payment_method, pg_map)
        mongo_doc["Chosen_PG"] = chosen_pg
        mongo_doc["Explanation"] = explanation

    else:
        tx_id = message.get("invoiceNumber")
        response = {
            "TransactionID": tx_id,
            "Chosen_PG": None,
            "version": None,
            "Message": f"{payment_method} not supported.",
        }

    asyncio.create_task(insert_to_mongo(mongo_doc))
    return response


def _handle_transaction_by_method(message: dict, payment_method: str,pg_map):

    # Select bandit instance
    manager = upi_bandit if payment_method == "UPI" else card_bandit

    # Reset if PG list changed
    new_pgs = pg_map.get(payment_method.lower(), [])
    manager.reset_bandit(new_pgs)

    bandit = manager.bandit
    active_pgs = manager.active_pgs
    version = manager.version

    # logger.info("**** Raw Message from Backend **** \n%s", message)
    transaction_data = extract_required_fields(message)
    # logger.info("Extracted transaction data: %s", transaction_data)

    if not transaction_data:
        raise HTTPException(400, "Missing required transaction fields")

    context = get_context(
        transaction_amount=transaction_data["transaction_amount"],
        sale_hour=transaction_data.get("sale_hour"),
        day_of_week=transaction_data.get("day_of_week"),
        payment_method=payment_method,
    )

    if context is None or not active_pgs:
        raise HTTPException(400, "No active PGs available.")

    allowed_arms = list(range(len(active_pgs)))

    explanation = bandit.select_arm_with_explanation(context, allowed_arms)
    chosen_arm = explanation["chosen_arm"]
    chosen_pg = active_pgs[chosen_arm]

    # Save transaction details
    try:
        insert_to_redis(
            redis_client,
            transaction_data.get("transaction_id"),
            int(chosen_arm),
            context.tolist(),
            chosen_pg,
            payment_method,
            transaction_data.get("sale_date"),
            transaction_data.get("sale_time"),
            transaction_data.get("success_rate_weight"),
            transaction_data.get("latency_weight"),
            version=version,
        )
        # logger.info("Queued Redis insert for transaction %s", transaction_data.get("transaction_id"))
    except Exception as e:
        logger.error("Failed to queue Redis insert: %s", e)


    response = {
        "TransactionID": transaction_data["transaction_id"],
        "Chosen_PG": chosen_pg,
        "version": version,
        "explanation": {
            "decision_type": explanation.get('decision_type'),
            "confidence": explanation.get('decision_confidence'),
            "top_features": explanation.get('top_contributing_features', []),
            "mean_reward_estimate": explanation.get('chosen_arm_details', {}).get('mean_estimate'),
            "exploration_bonus": explanation.get('chosen_arm_details', {}).get('exploration_bonus'),
            "total_pulls": explanation.get('total_pulls'),
            "arm_pulls": bandit.arm_pulls.get(chosen_arm, 0)
        },
    }

    return response, chosen_pg, response["explanation"]