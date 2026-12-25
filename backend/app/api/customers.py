from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.models import User

router = APIRouter()


@router.get("/customers", response_model=s.Page[s.CustomerRow])
def list_customers(
    q: str = "",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    raise NotImplementedError


@router.post("/customers", response_model=s.CustomerOut)
def create_customer(body: s.CustomerIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.get("/customers/{customer_id}", response_model=s.CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.patch("/customers/{customer_id}", response_model=s.CustomerOut)
def update_customer(
    customer_id: int, body: s.CustomerPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    raise NotImplementedError
