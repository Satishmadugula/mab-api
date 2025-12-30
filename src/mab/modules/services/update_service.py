from typing import Any, Dict
import numpy as np
import asyncio
from fastapi import HTTPException, BackgroundTasks
from logging_config import logger
from core.bandit_manager import upi_bandit, card_bandit
from core.config import redis_client, mongo_collection_requests,SAVE_FREQUENCY
from modules.schemas.models import BanditUpdateRequest
from modules.utils.update_utilities import (
    process_message,
    delete_transaction,
)
from modules.db.update_mongo_record import update_data_in_mongo


async def handle_update(bandit_update: BanditUpdateRequest, background_tasks: BackgroundTasks) -> Dict[str, Any]:
    """
    Handles reward updates for both UPI and CARD bandits.
    """
    message = bandit_update.message
    # payment_method = message.get("paymentMethod", "").upper()
    # logger.info("****  Received update request from Backend **** \n%s", message)

    result = await process_message(message, redis_client, mongo_collection_requests)
    logger.info("Result after message processing and reward calculation %s", result)

    if result is None:
        raise HTTPException(400, "Failed to process transaction update")

    transaction_id = result["transaction_id"]
    chosen_arm     = result["chosen_arm"]
    context        = np.array(result["context"])
    reward         = result["reward"]
    latency        = result["latency_sec"]
   
    # Extract which bandit to use (already read in process_message)
    stored_version = int(result.get("version"))
    payment_method = result.get("payment_method")

    # Select correct bandit instance
    manager = upi_bandit if payment_method == "UPI" else card_bandit

    # Version check (important!)
    if stored_version != manager.version:
        logger.warning(
            f"Version mismatch: Redis={stored_version}, manager={manager.version}. "
            "Using Redis version as source of truth."
        )

    bandit = manager.bandit
    active_pgs = manager.active_pgs
    version = stored_version

    if chosen_arm < 0 or chosen_arm >= len(active_pgs):
        raise HTTPException(400, "Chosen arm index out of range")

    chosen_pg_name = active_pgs[chosen_arm]

   
    # Compute θ old (before update)
    try:
        old_theta = np.linalg.inv(bandit.A[chosen_arm]) @ bandit.b[chosen_arm]
        old_theta = old_theta.flatten()
    except Exception:
        old_theta = None

   
    # APPLY BANDIT UPDATE
    bandit.update(chosen_arm, context, reward)
    logger.info("Updated %s bandit for transaction=%s", payment_method, transaction_id)

   
    # Compute θ new
    try:
        new_theta = np.linalg.inv(bandit.A[chosen_arm]) @ bandit.b[chosen_arm]
        new_theta = new_theta.flatten()
        theta_change = float(np.linalg.norm(new_theta - old_theta)) if old_theta is not None else 0.0
    except:
        theta_change = 0.0

   
    # Save bandit periodically
    if SAVE_FREQUENCY > 0 and bandit.total_pulls % SAVE_FREQUENCY == 0:
        # manager.save_bandit()
        asyncio.create_task(asyncio.to_thread(manager.save_bandit))
        logger.info("Saved updated %s bandit at pulls=%d", payment_method, bandit.total_pulls)


    # Update Mongo
    asyncio.create_task(
        update_data_in_mongo(
            mongo_collection_requests,
            transaction_id,
            reward,
            message,
        )
    )

    # Delete Redis entry
    # background_tasks.add_task(delete_transaction, redis_client, transaction_id)
    asyncio.create_task(asyncio.to_tread(delete_transaction, redis_client, transaction_id))


    return {
        "success": True,
        "Chosen_pg": chosen_pg_name,
        "Version": version,
        "Payment_Method": payment_method,
        "Reward": reward,
        "Latency": latency,
        "Model_Update_Summary": {
            "theta_change": theta_change,
            "arm_pulls": bandit.arm_pulls.get(chosen_arm, 0),
            "total_pulls": bandit.total_pulls,
            "average_reward": bandit.average_reward,
        },
    }
