from pydantic import BaseModel, Field
from typing import Dict,Any


class Transaction(BaseModel):
    message: Dict[str, Any]

class BanditUpdateRequest(BaseModel):
    message: Dict[str, Any]

class DataModel(BaseModel):
    payload: Dict[str, Any]