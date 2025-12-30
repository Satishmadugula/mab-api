import uuid
from datetime import datetime
import random


PAYMENT_METHODS = ["UPI", "CARD"]


def build_predict_payload():
    invoice = str(uuid.uuid4())
    payment_method = random.choice(PAYMENT_METHODS)

    return {
        "message": {
            "invoiceNumber": invoice,
            "paymentMethod": payment_method,        
            "merchantNumber": "543687998177280",
            "transactionamount": {
                "value": round(random.uniform(100, 2000), 2)
            },
            "saleDate": datetime.utcnow().strftime("%Y-%m-%d"),
            "saleTime": datetime.utcnow().strftime("%H:%M:%S"),
            "successRate": 50.0,
            "latency": 25.0
        }
    }


def build_update_payload(invoice_number: str, payment_method: str, approved: bool):
    return {
        "message": {
            "invoiceNumber": invoice_number,
            "paymentMethod": payment_method, 
            "transactionDateandTime": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S" ),
            "AuthorizationResponseCode": "00" if approved else "05"
        }
    }
