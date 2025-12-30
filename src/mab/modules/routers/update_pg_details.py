from fastapi import FastAPI,APIRouter,HTTPException
from fastapi.middleware.cors import CORSMiddleware
from logging_config import logger
from fastapi.responses import JSONResponse
from mab.modules.db.update_mongo_record import upsert_mongo_record
from mab.modules.schemas.models import DataModel
from core.config import collection_pg_info



router = APIRouter()
@router.post("/v1/update/pg-details")
async def receive_data(data: DataModel):
     """
    Update merchant data into MongoDB.
    """
     try:
         logger.info("Updating PG details for merchant")
         result = upsert_mongo_record(collection=collection_pg_info,data=data.payload)
         return {
             "message": "Data updated successfully",
             "document": result
         }
     except Exception as e:
         raise HTTPException(status_code=500, detail=str(e))
     
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # or specify ["http://localhost:4200"] etc.
    allow_credentials=True,
    allow_methods=["*"],  # important: allows OPTIONS, POST, GET, etc.
    allow_headers=["*"],
)
app.include_router(router)


# READINESS PROBE
@app.get("/ready")
async def readiness_probe():
    """
    Readiness probe for Kubernetes:
    Ensures MongoDB is reachable.
    If MongoDB is down → return 503 (not ready).
    """
    try:
        collection_pg_info.database.client.admin.command("ping")
    except Exception as e:
        logger.error("MongoDB readiness check failed", exc_info=e)
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "mongo_unreachable"}
        )
    return {
        "status": "ready",
        "dependencies": {
            "mongo": "connected"
        }
}



@app.get("/health")
async def health_check():
    """Lightweight liveness probe — checks if app is running."""
    return {"status": "alive"}
