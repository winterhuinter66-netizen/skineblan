from sqlalchemy import Column, Integer, BigInteger, String, DateTime, Boolean
from .database import Base
from datetime import datetime

class Setup(Base):
    __tablename__ = "setups"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(BigInteger, index=True)
    photo_url = Column(String)
    description = Column(String)
    status = Column(String, default="pending")  # pending, approved, rejected
    likes = Column(Integer, default=0)
    dislikes = Column(Integer, default=0)
    approved_at = Column(DateTime, nullable=True)

class Vote(Base):
    __tablename__ = "votes"
    user_id = Column(BigInteger, primary_key=True)
    setup_id = Column(Integer, primary_key=True)
    vote_type = Column(String)  # 'like' or 'dislike'