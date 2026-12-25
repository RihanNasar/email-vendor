from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.events import Actor
from app.domain.models import Customer, User
from app.services import customers

router = APIRouter()


def _get(db: Session, customer_id: int) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(404, "No such customer")
    return customer


@router.get("/customers", response_model=s.Page[s.CustomerRow])
def list_customers(
    q: str = "",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    where = []
    if q := q.replace("\x00", "").strip():
        columns = (Customer.name, Customer.contact_name, Customer.email, Customer.domain, Customer.phone)
        where.append(or_(*(c.icontains(q, autoescape=True) for c in columns)))
    order = (func.lower(Customer.name), Customer.id)
    rows = db.scalars(select(Customer).where(*where).order_by(*order).limit(limit).offset(offset)).all()
    total = db.scalar(select(func.count(Customer.id)).where(*where)) or 0
    return s.Page[s.CustomerRow](items=customers.to_rows(db, rows), total=total)


@router.post("/customers", response_model=s.CustomerOut)
def create_customer(body: s.CustomerIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    customer = customers.create(db, body.model_dump(), Actor.user(user))
    db.commit()
    return customers.to_out(db, customer)


@router.get("/customers/{customer_id}", response_model=s.CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return customers.to_out(db, _get(db, customer_id))


@router.patch("/customers/{customer_id}", response_model=s.CustomerOut)
def update_customer(
    customer_id: int, body: s.CustomerPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    customer = _get(db, customer_id)
    customers.update(db, customer, body.model_dump(exclude_unset=True), Actor.user(user))
    db.commit()
    return customers.to_out(db, customer)
