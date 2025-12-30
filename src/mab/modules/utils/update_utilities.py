import numpy as np
from logging_config import logger
import json
from datetime import datetime,timedelta
from bson.objectid import ObjectId
from fastapi import HTTPException


def delete_transaction(redis_client, transaction_id):
    """
    Delete the transaction with the given transaction_id from Redis.

    Args:
        redis_client: A Redis client instance.
        transaction_id: The transaction ID to delete.

    Raises:
        ConnectionError: If the Redis client is not initialized.
    """
    try:
        if not redis_client:
            logger.error("Redis client is not initialized")
            raise ConnectionError("Redis client is not initialized")
        key = f"Transaction:{transaction_id}"
        redis_client.delete(key)
        logger.info("Deleted transaction with key %s", key)
    except Exception as e:
        logger.error("Error deleting transaction from Redis:   %s", e)
    

def extract_required_fields(data):
    """
    Extract required fields from the input data.

    Args:
        data (dict): The input transaction data (response).

    Returns:
        dict: A dictionary containing 'transaction_id', 'transactionDateandTime', 
            and 'AuthorizationResponseCode'.
    """
    try:
        # logger.info("Extracting required fields from data: %s", data)
        if isinstance(data, dict) and len(data) == 1 and isinstance(list(data.values())[0], dict):
            data = list(data.values())[0]
        transaction_id = data.get("invoiceNumber")
        txn_datetime = data.get("transactionDateandTime") 
        auth_code = data.get("AuthorizationResponseCode")
        missing_fields = [
            field for field, value in {
                "invoiceNumber": transaction_id,
                "transactionDateandTime": txn_datetime,
                "AuthorizationResponseCode": auth_code
            }.items() if value is None
        ]

        if missing_fields:
            logger.error(f"Missing fields from Response Body for Transaction_id {transaction_id} : {missing_fields}")
            return None 

        status = "APPROVED" if auth_code == "00" else "DECLINED"

        return {
            'transaction_id': transaction_id,
            'transactionDateandTime': txn_datetime,
            'status': status,
        }
    except Exception as e:
        logger.error("Error extracting required fields: %s", e)
        raise


def get_data_from_redis(redis_client, transaction_id):
    """
    Retrieve the transaction data from Redis given a transaction ID.

    Args:
        redis_client (redis.Redis): The Redis client to use.
        transaction_id (str): The transaction ID to retrieve.

    Returns:
        dict: The retrieved transaction data, or None if no transaction with the given
            ID was found. The transaction data includes the keys 'chosen_arm', 'context',
            and 'chosen_pg'. The 'context' value is a JSON-encoded list of floats.
    """
    key = f"Transaction:{transaction_id}"
    try:
        transaction_data = redis_client.hgetall(key)
        if not transaction_data:
            logger.warning("No transaction found with key   %s", key)
            return None
        
        # Decode bytes to string (if needed) and parse context JSON
        decoded_data = {
            k.decode() if isinstance(k, bytes) else k:
            v.decode() if isinstance(v, bytes) else v
            for k, v in transaction_data.items()
        }

        if "context" in decoded_data:
            decoded_data["context"] = json.loads(decoded_data["context"])

        logger.info("Retrieved transaction with key %s", key)
        return decoded_data

    except Exception as e:
        logger.error("Error retrieving transaction from Redis:   %s", e)
        raise



#  Function to get_pg_success_rate (5-minute success rate)
async def get_pg_success_rate(collection, chosen_pg: str) -> float:
    """
    Get success rate (%) of a payment gateway in the last 5 minutes.
    Uses:
      - 'Chosen_PG' as top-level field
      - 'Response_Body.AuthorizationResponseCode' for approval status
    Returns 0.0 if no transactions found.
    """
    try:
        now = datetime.utcnow()
        five_minutes_ago = now - timedelta(minutes=5)
        oid = ObjectId.from_datetime(five_minutes_ago)

        pipeline = [
            {
                "$match": {
                    "_id": {"$gte": oid},
                    "Chosen_PG": chosen_pg,
                    "Response_Body.AuthorizationResponseCode": {"$exists": True}
                }
            },
            {
                "$group": {
                    "_id": "$Chosen_PG",
                    "total_txns": {"$sum": 1},
                    "approved_txns": {
                        "$sum": {
                            "$cond": [
                                {"$eq": ["$Response_Body.AuthorizationResponseCode", "00"]},
                                1,
                                0
                            ]
                        }
                    }
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "Chosen_PG": "$_id",
                    "total_txns": 1,
                    "approved_txns": 1,
                    "success_rate": {
                        "$cond": [
                            {"$gt": ["$total_txns", 0]},
                            {
                                "$multiply": [
                                    {"$divide": ["$approved_txns", "$total_txns"]},
                                    100
                                ]
                            },
                            0
                        ]
                    }
                }
            }
        ]

        cursor = collection.aggregate(pipeline)
        result = await cursor.to_list(length=None)
        if result and result[0].get("success_rate") is not None:
            return float(result[0]["success_rate"])
        else:
            return 0.0

    except Exception as e:
        logger.error(f"Error computing success rate for {chosen_pg}: {e}")
        return 0.0
    

async def process_message(message:dict, redis_client, mongo_collection):
    """
    Process a transaction message, compute latency and weighted reward
    using recent success rate (5-min window) from MongoDB and dynamic
    weights stored in Redis.

    Args:
        message (dict): Transaction message with 'AuthorizationResponseCode', 'transaction_id', etc.
        redis_client: Redis client instance for fetching transaction context.
        mongo_collection: MongoDB collection for fetching recent success rates.
    
    Returns:
        dict: {
            'transaction_id': str,
            'chosen_arm': int,
            'context': np.ndarray,
            'latency_sec': float,
            'reward': float
        }
    """
    try:

        if not isinstance(message, dict):
            raise HTTPException(400,"Invalid message format: Expected JSON object.")
        
        extracted_data = extract_required_fields(message)

        if not extracted_data:
            raise HTTPException(400, "Required fields missing, waiting for next callback.")

        transaction_id = extracted_data.get("transaction_id")
        if not transaction_id:
            logger.error("Transaction ID is missing in the extracted data.")
            raise HTTPException(400,"Transaction ID missing in callback payload.")

        logger.info("Processing TransactionID:   %s", transaction_id)
        logger.info("Extracted transaction data for updating:  %s", extracted_data)

        status = extracted_data['status']  # APPROVED / DECLINED
        txn_datetime_str = extracted_data.get("transactionDateandTime")  # e.g. "2025-07-29T11:04:45"
        
        transaction_record = get_data_from_redis(redis_client, transaction_id)
        # transaction_record contains chosen_arm,context,chosen_pg,sale_date,sale_time
        logger.info("Transaction record from redis  %s", transaction_record)

        if not transaction_record:
            logger.error("No record found for TransactionID: %s", transaction_id)
            raise HTTPException(404,f"No transaction record found in Redis for {transaction_id}")
        
        # --- Latency calculation ---
        sale_date = transaction_record.get("sale_date")   # e.g. "2025-06-24"
        sale_time = transaction_record.get("sale_time")   # e.g. "10:45"
        chosen_pg = transaction_record.get("chosen_pg") or transaction_record.get("Chosen_PG")
        context = np.array(transaction_record["context"])
        chosen_arm = int(transaction_record["chosen_arm"])
        success_rate_weight = float(transaction_record.get("success_rate_weight", 50.0)) / 100.0
        latency_weight = float(transaction_record.get("latency_weight", 25.0)) / 100.0


        if sale_date and sale_time and txn_datetime_str:
            try:
                sale_dt = datetime.strptime(f"{sale_date} {sale_time}", "%Y-%m-%d %H:%M:%S")  # Parse sale datetime (with seconds)
                txn_dt = datetime.strptime(txn_datetime_str, "%Y-%m-%dT%H:%M:%S")
                delay_seconds = (txn_dt - sale_dt).total_seconds()
            except Exception as e:
                logger.warning(f"Could not calculate latency: {e}")
                delay_seconds = 0
        else:
            delay_seconds = 0

        # --- Get 5-min success rate ---
        recent_success_rate = await get_pg_success_rate(mongo_collection, chosen_pg)
        logger.info(f"**** Success rate for {chosen_pg} in last 5 mins: {recent_success_rate}% ****")
        if recent_success_rate == 0.0:
            recent_success_rate = 20.0     # baseline fallback if no data
            logger.info(f"------- Success rate for {chosen_pg} in last 5 mins: {recent_success_rate}% --------")
        
        # Weighted reward (based on success rate & latency)
        txn_success_rate = recent_success_rate / 100.0
        txn_latency = min(delay_seconds / 60.0, 1.0)  # normalize latency 0–1

        # reward calculation
        if status == "APPROVED":
            weighted_reward = round((
                (txn_success_rate * success_rate_weight)
                - (txn_latency * latency_weight)
            ),3)
            reward = max(weighted_reward, -1.0)
        else:
            reward = -1.0

        logger.info("----Calculated reward: %s, delay_seconds: %s, status: %s for transaction_id: %s", reward, delay_seconds, status, transaction_id)
        return {
            "transaction_id":transaction_id,
            "chosen_arm": chosen_arm,
            "context": context,
            "latency_sec": delay_seconds,
            "reward": reward,
            "payment_method": transaction_record.get("payment_method"),
            "version": transaction_record.get("version"),
        }

    except Exception as e:
        if isinstance(e, HTTPException):
            logger.error("Error processing message: %s", e.detail)
        else:
            logger.error("Error processing message: %s", e)
        raise
