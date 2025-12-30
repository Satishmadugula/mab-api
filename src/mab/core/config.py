from pathlib import Path
from dotenv import load_dotenv
import os
import time
from logging_config import logger
from modules.integrations.connections import ConnectionManager

BASE_DIR = Path(__file__).resolve()

# Walk up until we find .env or repo marker
for parent in BASE_DIR.parents:
    if (parent / ".env").exists():
        load_dotenv(parent / ".env")
        break

#----------------- REDIS CONFIGURATION ----------------------------

redis_host = os.getenv("TOUCAN_REDIS_HOST")
redis_port = int(os.getenv("TOUCAN_REDIS_PORT", "6379"))
redis_db = int(os.getenv("TOUCAN_REDIS_DB", "0"))
redis_username = os.getenv("TOUCAN_REDIS_USERNAME")
redis_password = os.getenv("TOUCAN_REDIS_PASS")
redis_tls = os.getenv("TOUCAN_REDIS_TLS", "false").lower() == "true"
redis_cluster_nodes = os.getenv("TOUCAN_REDIS_CLUSTER_NODES")


def get_redis_with_retry(max_retries: int = 3, delay: int = 2):
    """Create a Redis client with exponential backoff retry."""
    manager = ConnectionManager(
        mongo_uri=None,
        redis_host=redis_host,
        redis_port=redis_port,
        redis_db=redis_db,
        redis_username=redis_username,
        redis_password=redis_password,
        redis_tls=redis_tls,
        redis_cluster_nodes=redis_cluster_nodes,
    )

    last_error = None

    for attempt in range(1, max_retries + 1):
        try:
            logger.info("[REDIS] Attempt %d/%d", attempt, max_retries)
            client = manager.create_redis_client()
            client.ping()
            logger.info("[REDIS] Connected successfully")
            return client
        except Exception as e:
            last_error = e
            if attempt < max_retries:
                time.sleep(delay * (2 ** (attempt - 1)))

    # Log ONCE here
    raise ConnectionError(
        f"Failed to connect to Redis after {max_retries} attempts: {last_error}"
    )

try:
    redis_client = get_redis_with_retry()
except Exception as e:
    logger.error("[REDIS] Redis unavailable at startup: %s", e)
    redis_client = None


#------------------- MONGO CONFIGURATION ----------------------------------

mongo_uri = os.getenv("TOUCAN_SUPERSTREAM_MONGO_STR")
mongo_db_name = os.getenv("TOUCAN_SUPERSTREAM_MONGO_DBNAME")
mongo_coll = os.getenv("MONGO_COLLECTION")
mongo_coll_pg_info = os.getenv("MONGO_COLLECTION_PG_INFO")

tls_cert_key_file = os.getenv("TLS_CERT_KEY_FILE")
tls_ca_file = os.getenv("TLS_CA_FILE")

if not mongo_uri:
    raise ValueError("Environment variable TOUCAN_SUPERSTREAM_MONGO_STR is REQUIRED")

def get_mongo_with_retry(max_retries: int = 3, delay: int = 2):
    """Create a MongoDB client with retries."""
    manager = ConnectionManager(
        mongo_uri=mongo_uri,
        redis_host=None,
    )

    for attempt in range(max_retries):
        try:
            logger.info(f"[MONGO] Attempt {attempt + 1}/{max_retries}")
            client = manager.create_mongo_client(tls_cert_key_file, tls_ca_file)
            client.admin.command("ping")
            logger.info("[MONGO] Connection successful")
            return client
        except Exception as e:
            logger.warning(f"[MONGO] Connection failed: {e}")
            if attempt < max_retries - 1:
                time.sleep(delay * (2 ** attempt))
    raise ConnectionError("Failed to connect to MongoDB after retries")
mongo_client = get_mongo_with_retry()

# Attach DB and collections AFTER Mongo is ready
mongo_db = mongo_client[mongo_db_name]
mongo_collection_requests = mongo_db[mongo_coll]
collection_pg_info = mongo_db[mongo_coll_pg_info]

logger.info(f"[MONGO] Connected to database: {mongo_db_name}")
logger.info(f"[MONGO] Request collection: {mongo_coll}")
logger.info(f"[MONGO] PG INFO collection: {mongo_coll_pg_info}")

#---------------------- BANDIT CONFIGURATION ----------------------

# ORDER MATTERS – must match get_context()
BANDIT_FEATURE_NAMES = [
    "amount_scaled",
    "sale_hour",
    "day_of_week",
    "payment_method",
]

BANDIT_N_FEATURES = len(BANDIT_FEATURE_NAMES)
BANDIT_ALPHA = float(os.getenv("BANDIT_ALPHA", "0.1"))

#-------------------- OTHER GLOBAL CONFIGS --------------------------

TOTAL_NO_OF_TRANSACTIONS_TO_SAVE_MODEL = int(
    os.getenv("TOTAL_NO_OF_TRANSACTIONS_TO_SAVE_MODEL", "1000"))
SAVE_FREQUENCY = TOTAL_NO_OF_TRANSACTIONS_TO_SAVE_MODEL
AMOUNT_SCALING_FACTOR = 18.0
logger.info("[CONFIG] Configuration loaded successfully")


# EXPORT PUBLIC VARIABLES
__all__ = [
    "redis_client",
    "mongo_client",
    "mongo_db",
    "mongo_collection_requests",
    "collection_pg_info",
    "TOTAL_NO_OF_TRANSACTIONS_TO_SAVE_MODEL",
    "AMOUNT_SCALING_FACTOR",
    "BANDIT_FEATURE_NAMES",
    "BANDIT_N_FEATURES",
    "BANDIT_ALPHA",
]
