from locust import HttpUser, task, between
from payloads import build_predict_payload, build_update_payload
import random
import time


class PGSelectionUser(HttpUser):
    wait_time = between(1, 2)

    def on_start(self):
        # Store predicted transactions for update
        self.pending_transactions = []

    @task(3)
    def predict_pg(self):
        payload = build_predict_payload()

        with self.client.post(
            "/v1/transactions/pg-selection",
            json=payload,
            name="PREDICT_PG",
            catch_response=True
        ) as response:

            if response.status_code == 200:
                message = payload["message"]

                self.pending_transactions.append({
                    "invoice": message["invoiceNumber"],
                    "payment_method": message["paymentMethod"],
                    "created_at": time.time()
                })

                response.success()
            else:
                response.failure(response.text)


    @task(1)
    def update_pg(self):
        if not self.pending_transactions:
            return

        txn = self.pending_transactions[0]

        # wait for Redis background task to complete
        if time.time() - txn["created_at"] < 2:
            return

        payload = build_update_payload(
            invoice_number=txn["invoice"],
            payment_method=txn["payment_method"],
            approved=random.choice([True, True, False])
        )

        with self.client.post(
            "/v1/transactions/update-bandit",
            json=payload,
            name="UPDATE_PG",
            catch_response=True
        ) as response:

            if response.status_code == 200:
                self.pending_transactions.pop(0)
                response.success()
            else:
                # keep transaction → retry later
                response.failure(response.text)
