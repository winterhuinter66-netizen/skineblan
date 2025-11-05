from pydantic import BaseModel
from typing import Optional

class SetupCreate(BaseModel):
    photo_url: str
    description: str

class VoteCreate(BaseModel):
    setup_id: int
    vote_type: str  # 'like' or 'dislike'