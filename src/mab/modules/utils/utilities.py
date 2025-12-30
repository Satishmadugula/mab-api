import os
import pickle
import numpy as np
from logging_config import logger
import json
from core.config import mongo_client,mongo_collection_requests,redis_client,AMOUNT_SCALING_FACTOR
 
 
# # accept both upi and card payments
# async def initialize_pg_encoder():
#     """
#     Returns active PGs separated by payment method:
#       {
#         "upi": [...],
#         "card": [...],
#       }
#     """
#     pg_doc = await collection_pg_info.find_one({})
#     # logger.info(f"pg collection: {pg_doc}")

#     if not pg_doc:
#         logger.error("PG_INFO collection is empty. No active pgs to initialize")
#         return {
#             "upi_active_pgs": [],"card": []
#         }
    
#     exclude_keys = {"_id","merchantNumber"}

#     upi = []
#     card = []

#     for pg_name, pg_info in pg_doc.items():
#         if (
#             pg_name in exclude_keys or 
#             not isinstance(pg_info,dict) or
#             pg_info.get("status") != "Active"
#         ):
#             continue

#         payment_method = pg_info.get("Payment_Method",[])

#         if "UPI" in payment_method:
#             upi.append(pg_name)
#         if "Card" in payment_method:
#             card.append(pg_name)

#     logger.info("Active UPI PGs: %s", upi)
#     logger.info("Active CARD PGs: %s", card)

#     return {
#         "upi":upi,
#         "card":card,
#     }


REDIS_KEY = "pg_info:active"
async def initialize_pg_encoder():
    """
    Returns active PGs separated by payment method:
      {"upi": [...],"card": [...],}
    """

    raw = redis_client.get(REDIS_KEY)

    if not raw:
        logger.error("Redis key %s is empty. No active PGs found.", REDIS_KEY)
        return {
            "upi": [],
            "card": [],
        }

    try:
        pg_doc = json.loads(raw)
    except Exception as e:
        logger.error("Failed to decode Redis PG JSON: %s", e)
        return {
            "upi": [],
            "card": [],
        }

    upi = []
    card = []

    for pg_name, pg_info in pg_doc.items():
        if not isinstance(pg_info, dict):
            continue

        if pg_info.get("status") != "Active":
            continue

        payment_methods = pg_info.get("Payment_Method", [])

        if "UPI" in payment_methods:
            upi.append(pg_name)

        if "Card" in payment_methods:
            card.append(pg_name)

    logger.info("Active UPI PGs (from Redis): %s", upi)
    logger.info("Active CARD PGs (from Redis): %s", card)

    return {
        "upi": upi,
        "card": card,
    }


# Load Bandit Model
def load_bandit_model(file_path):
    """
    Loads a bandit model from a file, or returns None if the file is not found.

    Args:
        file_path: The path to the file containing the bandit model to load.

    Returns:
        The loaded bandit model, or None if the file is not found.
    """
    if os.path.exists(file_path):
        with open(file_path, "rb") as f:
            bandit = pickle.load(f)
        logger.info("Bandit model loaded from file")
        return bandit
    else:
        logger.info("Bandit model file not found, initializing new model")
        return None
 

# Context generation
def get_context(transaction_amount=None,sale_hour=None,day_of_week=None, payment_method=None):
    """
    Generate context vector for the bandit model given transaction details.

    The context is represented as [amount_scaled, hour_of_day, day_value], where:
      - amount_scaled: Natural log of (transaction_amount + 1) divided by 18.0 
        to normalize values into a small range. Defaults to 0.0 if amount is not provided.
      - hour_of_day: Integer representing the transaction hour (0-23). Defaults to 0.
      - day_value: Integer representing the day of the week (1-7). Defaults to 0 if not provided.
      - payment method: UPI(0) or CARD(1)

    Args:
        transaction_amount (float | str, optional): Transaction amount. Used to compute amount_scaled.
        sale_hour (int, optional): Hour of the transaction (0-23).
        day_of_week (int, optional): Day of the week (1-7).

    Returns:
        np.ndarray: A NumPy array representing the generated context [amount_scaled, hour_of_day, day_value].
                    Returns None if an error occurs.
    """
    try:
        logger.info("Generating context for bandit model")

        # AMOUNT_SCALING_FACTOR = 18.0
        amount_scaled = round(np.log1p(float(transaction_amount)) / (AMOUNT_SCALING_FACTOR),4) if transaction_amount is not None else 0.0 
        hour_of_day = int(sale_hour) if sale_hour is not None else 0  
        day_value = int(day_of_week) if day_of_week else 0   # raw integer 1-7
        payment_method_encoded = 1 if str(payment_method).upper() == "CARD" else 0


        # Final context
        context = np.array([amount_scaled, hour_of_day, day_value,payment_method_encoded])
        logger.info("Context generated: %s", context)
        return context
 
    except Exception as e:
        logger.error("Error generating context: %s", e)
        return None
 
async def insert_to_mongo(doc: dict):
    """
    Insert a single final document into MongoDB.
    The doc is expected to contain:
      - Request_Body (always)
      - Chosen_PG (maybe None)
      - Explanation (maybe None)
    """
    logger.info("Inserting data into MongoDB")
    if not mongo_client:
        logger.error("MongoDB client is not initialized")
        raise ConnectionError("MongoDB client is not initialized")
    try:
        await mongo_collection_requests.insert_one(doc)
        logger.info("Data inserted into MongoDB")
    except Exception as e:
        logger.error("Error inserting data into MongoDB: %s", e)
        raise
 
def insert_to_redis(redis_client, transaction_id, chosen_arm, context, chosen_pg, payment_method, sale_date, sale_time, success_rate_weight, latency_weight, version=None):
    """
    Insert transaction data into Redis under key "Transaction:<transaction_id>".

    Args:
        redis_client: Redis client instance.
        transaction_id: Unique transaction ID.
        chosen_arm: Index of the chosen arm from the bandit model.
        context: JSON-encoded context vector.
        chosen_pg: Selected payment gateway name.
        payment_method: UPI or CARD
        sale_date: Transaction date (YYYY-MM-DD).
        sale_time: Transaction time (HH:MM:SS).

    Raises:
        Exception: If data insertion into Redis fails.
    """
    key = f"Transaction:{transaction_id}"
    transaction_data = {
        "chosen_arm": chosen_arm,
        "context": json.dumps(context),
        "chosen_pg": chosen_pg,
        "payment_method": payment_method.upper(),
        "sale_date": sale_date,    # <-- add this
        "sale_time": sale_time,    # <-- add this
        "success_rate_weight": success_rate_weight,
        "latency_weight" : latency_weight,
        "version": version, # added this for the versioning
    }  
    try:
        redis_client.hset(key, mapping=transaction_data)
        logger.info("Saved transaction with key: %s", key)
    except Exception as e:
        logger.error("Error inserting data into Redis: %s", e)
        raise
    else:
        logger.info("Transaction %s inserted into Redis", transaction_id)
