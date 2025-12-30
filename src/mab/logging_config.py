# logger_config.py
import os
import logging
from logging.handlers import TimedRotatingFileHandler

# Set up base logger
logger = logging.getLogger("api_server")
logger.setLevel(logging.INFO)  # Set global level

# Avoid duplicate logs if logger is imported multiple times
if not logger.handlers:
    base_path = os.path.dirname(os.path.abspath(__file__))
    log_file = os.path.join(base_path, "logs", "preprocess.log")
    
    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    # File handler
    file_handler = TimedRotatingFileHandler(log_file, when="midnight", interval=1, backupCount=5)
    file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
    logger.addHandler(file_handler)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
    logger.addHandler(console_handler)
