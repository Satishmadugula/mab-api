from motor.motor_asyncio import AsyncIOMotorClient
import redis
from redis.cluster import RedisCluster
from logging_config import logger

class ConnectionManager:
    """
    Unified manager for MongoDB and Redis (single-node or cluster mode).
    """
    def __init__(self, mongo_uri, redis_host=None, redis_port=None, redis_db=0,redis_username=None, redis_password=None, redis_tls=False, redis_cluster_nodes=None):
    # def __init__(self, mongo_uri, redis_host, redis_username=None, redis_password=None): 
        """
        Initialize a ConnectionManager.

        Args:
            mongo_uri (str): The MongoDB connection URI.
            redis_host (str): The Redis host.
            redis_port (int): The Redis port.
            redis_db (int, optional): The Redis database number. Defaults to 0.
        """
        self.mongo_uri = mongo_uri
        self.redis_host = redis_host
        self.redis_port = redis_port
        self.redis_db = redis_db
        self.redis_username = redis_username
        self.redis_password = redis_password
        self.redis_tls = str(redis_tls).lower() == "true"
        self.redis_cluster_nodes = redis_cluster_nodes or None

        logger.info("ConnectionManager initialized with MongoDB URI '%s' and Redis host '%s'", self.mongo_uri, self.redis_host)

    def create_mongo_client(self, tls_cert_key_file, tls_ca_file):
        """
        Create a MongoDB client.

        Args:
            tls_cert_key_file (str): The file path for the TLS certificate key file.
            tls_ca_file (str): The file path for the TLS CA file.

        Returns:
            MongoClient: The MongoDB client, or None if the client could not be created.
        """
        try:
            logger.info("Connecting to MongoDB at %s", self.mongo_uri)
            mongo_client = AsyncIOMotorClient(
                self.mongo_uri,
                tls=True,
                tlsCertificateKeyFile=tls_cert_key_file,
                tlsCAFile=tls_ca_file,
            )
            # mongo_client.list_database_names()
            # mongo_client.admin.command('ping')  # Validate the connection
            logger.info("MongoDB connection successful.")
            return mongo_client

        except Exception as e:
            logger.error("Failed to create MongoDB client: %s", e, exc_info=True)
            return None

    def create_redis_client(self):
            """
            Create a Redis client (cluster if redis_cluster_nodes is set, else single-node).
            """
            
            # ---- CLUSTER MODE ----
            if self.redis_cluster_nodes:
                raw_nodes = self.redis_cluster_nodes.split(",")
                startup_nodes = []

                for raw in raw_nodes:
                    node = raw.strip()
                    if not node:
                        # skip empty entries (e.g. trailing comma)
                        continue

                    parts = node.split(":")
                    if len(parts) != 2:
                        logger.error(
                            "Invalid Redis cluster node format '%s'. Expected 'host:port'. "
                            "Full redis_cluster_nodes='%s'",
                            node,
                            self.redis_cluster_nodes,
                        )
                        raise ValueError(f"Invalid Redis cluster node format: {node}")

                    host = parts[0].strip()
                    port = int(parts[1].strip())
                    startup_nodes.append({"host": host, "port": port})

                logger.info("Initializing RedisCluster with startup_nodes=%s", startup_nodes)

                redis_client = RedisCluster(
                    startup_nodes=startup_nodes,
                    username=self.redis_username,
                    password=self.redis_password,
                    ssl=self.redis_tls,
                    decode_responses=True,
                    socket_connect_timeout=5,
                )

            # ---- SINGLE-NODE MODE ----
            else:
                if not self.redis_host:
                    raise ValueError(
                        "Redis host not configured. "
                        "Set TOUCAN_REDIS_HOST or TOUCAN_REDIS_CLUSTER_NODES."
                    )

                redis_client = redis.Redis(
                    host=self.redis_host,
                    port=self.redis_port or 6379,
                    db=self.redis_db,
                    username=self.redis_username,
                    password=self.redis_password,
                    ssl=self.redis_tls,
                    decode_responses=True,
                    socket_connect_timeout=5,
                )

            # Validate connection
            redis_client.ping()
            return redis_client
