from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.security import allowed, client_ip, current_user, issue_token, public_access, signup_limiter
from app.domain import plans
from app.domain import schemas as s
from app.domain.models import User
from app.mail import system
from app.services import billing, signup, workspaces

router = APIRouter()
website = APIRouter(dependencies=[Depends(public_access)])


# --- Inside the app ---


@router.get("/billing", response_model=s.BillingOut)
def get_billing(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return billing.to_out(db)


@router.post("/billing/plan", response_model=s.BillingStep)
def choose_plan(body: s.PlanChoice, user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    """The first time this answers with the address of the payment page. After that the plan changes straight away."""
    url = billing.choose(db, user, body.plan, body.interval)
    db.commit()
    return s.BillingStep(url=url, billing=billing.to_out(db))


@router.post("/billing/refresh", response_model=s.BillingOut)
def refresh_billing(user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    """Back from the payment page: ask how it went instead of waiting to be told."""
    workspace = billing._here(db)
    if workspace.plan != "managed":
        billing.refresh(db, workspace)
    db.commit()
    return billing.to_out(db)


@router.post("/billing/cancel", response_model=s.BillingOut)
def cancel_plan(body: s.CancelIn, user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    billing.cancel(db, user, body.cancel)
    db.commit()
    return billing.to_out(db)


@router.post("/billing/portal", response_model=s.UrlOut)
def billing_portal(user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    return s.UrlOut(url=billing.portal(db))


# --- From Stripe. Proves itself with a signature instead of a login ---

hook = APIRouter()


@hook.post("/billing/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    payload = await request.body()
    if len(payload) > 1_000_000:
        raise HTTPException(413, "Too large")
    billing.check_signature(payload, request.headers.get("stripe-signature", ""))
    from fastapi.concurrency import run_in_threadpool

    await run_in_threadpool(billing.heard, db, payload)
    return {"received": True}


# --- The website ---


@website.get("/public/plans", response_model=s.PublicPlans)
def public_plans():
    return s.PublicPlans(
        signup_open=signup.is_open(),
        trial_days=plans.TRIAL_DAYS,
        currency=plans.CURRENCY,
        contact_email=settings.sales_email or None,
        contact_phone=settings.sales_phone or None,
        plans=billing.offer(),
    )


@website.post("/public/signup", response_model=s.MailSent)
def sign_up(body: s.SignupIn, request: Request, db: Session = Depends(get_db)):
    signup_limiter.check(client_ip(request))
    signup_limiter.check(f"to:{body.email.lower()}")
    link = signup.start(db, **body.model_dump())
    return s.MailSent(dev_link=link)


@website.post("/public/signup/look", response_model=s.SignupLook)
def look_at_signup(body: s.TokenIn, db: Session = Depends(get_db)):
    claims = signup.look(db, body.token)
    return s.SignupLook(company=claims["company"], name=claims["name"], email=claims["email"])


@website.post("/public/signup/confirm", response_model=s.SignupDone)
def confirm_signup(body: s.NewPasswordIn, db: Session = Depends(get_db)):
    claims = signup.look(db, body.token)
    member = signup.finish(db, body.token, body.password)
    token = issue_token(db, member.user, member.workspace_id)
    return s.SignupDone(token=token, user=workspaces.user_out(member), plan=claims["plan"], interval=claims["interval"])


@website.post("/public/password/forgot", response_model=s.MailSent)
def forgot_password(body: s.ForgotIn, request: Request, later: BackgroundTasks, db: Session = Depends(get_db)):
    """Answers the same for an address we do not know."""
    signup_limiter.check(client_ip(request))
    signup_limiter.check(f"to:{body.email.lower()}")
    mail = signup.forgot(db, body.email)
    if mail and system.pretend():
        return s.MailSent(dev_link=signup.send_link(*mail))
    if mail:
        later.add_task(signup.send_link, *mail)
    return s.MailSent(dev_link=None)


@website.post("/public/password/reset", response_model=s.Done)
def reset_password(body: s.NewPasswordIn, db: Session = Depends(get_db)):
    signup.reset(db, body.token, body.password)
    return s.Done()
