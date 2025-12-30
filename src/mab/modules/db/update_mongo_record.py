import logging
from motor.motor_asyncio import AsyncIOMotorCollection
from fastapi import HTTPException


logger = logging.getLogger(__name__)

async def update_data_in_mongo(collection: AsyncIOMotorCollection, transaction_id: str | int, reward: float, response_body: dict,):
    """
    Update the MongoDB document with the given transaction_id with the given chosen_arm, reward and response_body.

    Args:
        collection (Collection): The MongoDB collection to use.
        transaction_id (str | int): The transaction ID to update.
        Chosen_PG (str): Choosen PG from list of active pgs.
        reward (float): The reward to update.
        response_body (dict): The response body to update.

    Raises:
        Exception: If the update operation fails.
    """
    try:
        update_fields = { 
                        "Reward": reward,
                        "Response_Body": response_body,
                    }

        result = await collection.update_one(
            {"Request_Body.invoiceNumber": str(transaction_id)},
            {"$set": update_fields}
        )

        if result.matched_count == 0:
            logger.warning("No MongoDB document found with transaction_id %s to update.", transaction_id)
        elif result.modified_count > 0:
            logger.info("MongoDB updated successfully for transaction_id %s.", transaction_id)
        else:
            logger.info("MongoDB matched transaction_id %s, but no changes made.", transaction_id)

    except Exception as e:
        logger.error("Failed to update MongoDB for transaction_id %s: %s", transaction_id, e)


async def upsert_mongo_record(collection: AsyncIOMotorCollection,data:dict):
    try:
        # If data is wrapped (like {"additionalProp1": {...}}), unwrap it
        if len(data) == 1 and isinstance(next(iter(data.values())), dict):
            data = next(iter(data.values()))

        merchant_number = data.get("merchantNumber")
        if not merchant_number:
            raise ValueError("merchantNumber is required for updating")
        await collection.find_one_and_update(
            {"merchantNumber": merchant_number},
            {"$set": data},
            upsert=True,
        )

        return {"merchantNumber":merchant_number}
        
    except Exception as e:
        logger.error("Error updating data into MongoDB: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"MongoDB update failed: {str(e)}")


