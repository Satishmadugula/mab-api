from fastapi import HTTPException
from logging_config import logger
import pytz
from datetime import datetime


def extract_required_fields(data):
    try:
        logger.info("Extracting required fields from data for API")
        result = {}

        # If there's only one top-level key like "additionalProp1", unwrap it
        if isinstance(data, dict) and len(data) == 1:
            sole_value = list(data.values())[0]
            if isinstance(sole_value, dict):
                data = sole_value  # Flatten the message

        logger.debug(f"Input data----: {data}")


        result = {
            'transaction_id': str(data.get("invoiceNumber")),
            'transaction_amount': float(data["transactionamount"]["value"]) if isinstance(data.get("transactionamount"), dict) and "value" in data["transactionamount"] else None,
            # 'payment_method': data.get("paymentMethod"),
            'merchant_id': str(data.get("merchantNumber")),
            'sale_date': data.get("saleDate"),   # <-- add this
            'sale_time': data.get("saleTime"),   # <-- add this
            'success_rate_weight': float(data.get("successRate")) if data.get("successRate") is not None else 50.0,  # added default weights as 50 and 25
            'latency_weight': float(data.get("latency")) if data.get("latency") is not None else 25.0
        }


        # Check for missing (None) values
        optional_fields = {"success_rate_weight", "latency_weight"}
        missing_fields = [
            key for key, value in result.items()
            if value is None and key not in optional_fields
        ]
        if missing_fields:
            logger.error(f"Missing required fields: {missing_fields}")
            raise HTTPException(
                status_code=400,
                detail=f"Missing required fields: {', '.join(missing_fields)}"
            )

        # Get current IST time in ISO format with Z suffix
        ist = pytz.timezone('Asia/Kolkata')
        now_ist = datetime.now(ist)
        result["timestamp"] = now_ist
        result["change_in_pgs"] = True

        # ------------------------- iso format ----------------------------------------
        sale_date_str = result.get("sale_date")
        sale_time_str = result.get("sale_time")
        day_of_week = None
        sale_hour = None

        if sale_date_str:
            try:
                if "T" in sale_date_str:
                    # ISO format
                    dt_obj = datetime.fromisoformat(sale_date_str)
                    result["sale_date"] = dt_obj.date().isoformat()
                    if not sale_time_str:
                        result["sale_time"] = dt_obj.time().strftime("%H:%M:%S")
                else:
                    # Normal YYYY-MM-DD format
                    result["sale_date"] = datetime.strptime(sale_date_str, "%Y-%m-%d").date().isoformat()

                # If both date and time are available
                if result["sale_date"] and result["sale_time"]:
                    sale_datetime = datetime.strptime(
                        f"{result['sale_date']} {result['sale_time']}", "%Y-%m-%d %H:%M:%S"
                    )
                    day_of_week = sale_datetime.isoweekday()  # Monday=1, Sunday=7
                    sale_hour = sale_datetime.hour 

            except Exception as e:
                logger.error(f"Invalid saleDate/saleTime format: {e}")
                raise HTTPException(
                    status_code=400,
                    detail="Invalid format for saleDate or saleTime. "
                           "Expected 'YYYY-MM-DD' for date and 'HH:MM:SS' for time, "
                           "or full ISO format.",
                )

        result["day_of_week"] = day_of_week
        result["sale_hour"] = sale_hour

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error extracting fields: {e}")
        raise HTTPException(status_code=400, detail=f"Invalid request: {str(e)}")


