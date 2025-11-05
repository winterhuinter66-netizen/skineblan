# backend/main.py
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional, List
from datetime import datetime, timedelta
from . import models, schemas, database, auth
from .database import engine, SessionLocal
from sqlalchemy.orm import Session
from sqlalchemy import func

app = FastAPI(title="SkinTinder API")

# Разрешаем CORS для Mini App
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # в продакшене укажи свой домен
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Твой Telegram ID — только ты модератор
MODERATOR_TELEGRAM_ID = 123456789  # ← ЗАМЕНИ НА СВОЙ!

models.Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.post("/submit")
def submit_setup(
    data: schemas.SetupCreate,
    user: dict = Depends(auth.verify_telegram_webapp),
    db: Session = Depends(get_db)
):
    setup = models.Setup(
        user_id=user["id"],
        photo_url=data.photo_url,
        description=data.description,
        status="pending"
    )
    db.add(setup)
    db.commit()
    db.refresh(setup)
    return {"message": "Ожидает модерации", "setup_id": setup.id}

@app.get("/feed")
def get_random_setup(db: Session = Depends(get_db)):
    # Выдаём случайный одобренный сетап
    setup = db.query(models.Setup).filter(
        models.Setup.status == "approved"
    ).order_by(func.random()).first()
    if not setup:
        raise HTTPException(status_code=404, detail="Нет сетапов")
    return {
        "id": setup.id,
        "user_id": setup.user_id,
        "photo_url": setup.photo_url,
        "description": setup.description,
        "likes": setup.likes,
        "dislikes": setup.dislikes
    }

@app.post("/vote")
def vote(
    vote_data: schemas.VoteCreate,
    user: dict = Depends(auth.verify_telegram_webapp),
    db: Session = Depends(get_db)
):
    # Проверка: не голосовал ли уже
    existing = db.query(models.Vote).filter_by(
        user_id=user["id"], setup_id=vote_data.setup_id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Уже голосовал")

    # Регистрируем голос
    vote = models.Vote(
        user_id=user["id"],
        setup_id=vote_data.setup_id,
        vote_type=vote_data.vote_type
    )
    db.add(vote)

    # Обновляем счётчики
    setup = db.query(models.Setup).filter_by(id=vote_data.setup_id).first()
    if vote_data.vote_type == "like":
        setup.likes += 1
    else:
        setup.dislikes += 1

    db.commit()
    return {"status": "ok"}

# === МОДЕРАЦИЯ (только для тебя) ===

def require_moderator(user: dict = Depends(auth.verify_telegram_webapp)):
    if user["id"] != MODERATOR_TELEGRAM_ID:
        raise HTTPException(status_code=403, detail="Только модератор")
    return user

@app.get("/moderation/pending")
def get_pending_setups(
    user: dict = Depends(require_moderator),
    db: Session = Depends(get_db)
):
    setups = db.query(models.Setup).filter_by(status="pending").all()
    return setups

@app.post("/moderation/approve/{setup_id}")
def approve_setup(
    setup_id: int,
    user: dict = Depends(require_moderator),
    db: Session = Depends(get_db)
):
    setup = db.query(models.Setup).filter_by(id=setup_id).first()
    if not setup or setup.status != "pending":
        raise HTTPException(status_code=404)
    setup.status = "approved"
    setup.approved_at = datetime.utcnow()
    db.commit()
    return {"status": "approved"}

@app.post("/moderation/reject/{setup_id}")
def reject_setup(
    setup_id: int,
    user: dict = Depends(require_moderator),
    db: Session = Depends(get_db)
):
    setup = db.query(models.Setup).filter_by(id=setup_id).first()
    if setup:
        setup.status = "rejected"
        db.commit()
    return {"status": "rejected"}

@app.delete("/moderation/delete/{setup_id}")
def delete_setup(
    setup_id: int,
    user: dict = Depends(require_moderator),
    db: Session = Depends(get_db)
):
    setup = db.query(models.Setup).filter_by(id=setup_id).first()
    if setup:
        db.delete(setup)
        # Также удалим голоса (или оставим — по желанию)
        db.query(models.Vote).filter_by(setup_id=setup_id).delete()
        db.commit()
    return {"status": "deleted"}

# === СТАТИСТИКА ===

@app.get("/stats/top")
def get_top_setups(
    period: str = "all",  # day, week, month, all
    limit: int = 10,
    db: Session = Depends(get_db)
):
    query = db.query(models.Setup).filter_by(status="approved")
    if period == "day":
        query = query.filter(models.Setup.approved_at >= datetime.utcnow() - timedelta(days=1))
    elif period == "week":
        query = query.filter(models.Setup.approved_at >= datetime.utcnow() - timedelta(weeks=1))
    elif period == "month":
        query = query.filter(models.Setup.approved_at >= datetime.utcnow() - timedelta(days=30))

    setups = query.order_by(models.Setup.likes.desc()).limit(limit).all()
    return setups

@app.get("/stats/user/{user_id}")
def get_user_stats(user_id: int, db: Session = Depends(get_db)):
    setups = db.query(models.Setup).filter_by(user_id=user_id, status="approved").all()
    total_likes = sum(s.likes for s in setups)
    total_dislikes = sum(s.dislikes for s in setups)
    return {
        "user_id": user_id,
        "setups_count": len(setups),
        "total_likes": total_likes,
        "total_dislikes": total_dislikes,
        "setups": setups
    }

@app.get("/stats/global")
def get_global_stats(db: Session = Depends(get_db)):
    total_users = db.query(func.count(func.distinct(models.Setup.user_id))).scalar()
    total_setups = db.query(models.Setup).filter_by(status="approved").count()
    total_votes = db.query(models.Vote).count()
    return {
        "users": total_users or 0,
        "setups": total_setups,
        "votes": total_votes
    }