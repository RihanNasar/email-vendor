"""Where Meta delivers WhatsApp messages. Proven by their signature, never by a login."""

import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.db import get_db
from app.domain import schemas as s
from app.services import connections, whatsapp

hook = APIRouter()
MAX_BODY = 4 * 1024 * 1024


@hook.get("/whatsapp/{address}", include_in_schema=False)
def greet(address: str, request: Request, db: Session = Depends(get_db)):
    """Asked once, when somebody fills the address in at Meta."""
    connection = whatsapp.find(db, address)
    asked = request.query_params
    if connection is None or asked.get("hub.verify_token") != connection.config.get("verify_token"):
        raise HTTPException(403, "Not ours")
    return Response(asked.get("hub.challenge", "")[:200], media_type="text/plain")


async def _body(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise HTTPException(413, "Too large")
    return bytes(body)


@hook.post("/whatsapp/{address}", response_model=s.Ok, include_in_schema=False)
async def receive(address: str, request: Request, db: Session = Depends(get_db)):
    body = await _body(request)

    def work() -> None:
        connection = whatsapp.find(db, address)
        if connection is None:
            raise HTTPException(404, "Not ours")  # they try again for days, so nothing is lost while it is switched off
        secret = connections.unlock(db, connection).get("app_secret")
        if not secret or not whatsapp.signed(secret, body, request.headers.get("x-hub-signature-256")):
            raise HTTPException(403, "The signature is not right")
        try:
            said = json.loads(body)
        except ValueError:
            raise HTTPException(400, "Not JSON") from None
        if isinstance(said, dict):
            whatsapp.write_down(db, connection, said)

    await run_in_threadpool(work)
    return s.Ok()
