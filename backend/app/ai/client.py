"""The only place that talks to a language model.

Every call returns None on any failure, so callers always have to have a plan without AI.
Works with any OpenAI-compatible server (OPENAI_BASE_URL).
"""

import base64
import json
import logging
import re
import threading
import time
from collections.abc import Sequence
from typing import Any, Optional, TypeVar

import openai
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.config import settings
from app.core.db import utcnow
from app.domain import plans
from app.domain.models import AICall, Workspace

log = logging.getLogger(__name__)

S = TypeVar("S", bound=BaseModel)
Image = tuple[str, bytes]  # content type, data

MAX_OUTPUT_TOKENS = 4000
# USD per million tokens, input and output. A model that is not listed is logged without a cost.
PRICES = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-5": (1.25, 10.00),
    "gpt-5-mini": (0.25, 2.00),
    "gpt-5-nano": (0.05, 0.40),
    "o4-mini": (1.10, 4.40),
}

_lock = threading.Lock()
_client: Optional[openai.OpenAI] = None
_client_key: Optional[tuple] = None
# After repeated failures to reach the service, stop trying for a while: with an outage, every mail
# would otherwise wait for several timeouts.
_failures = 0
_paused_until = 0.0
PAUSE_AFTER, PAUSE_SECONDS = 2, 60


def enabled() -> bool:
    return bool(settings.openai_api_key)


def _get_client() -> openai.OpenAI:
    global _client, _client_key
    key = (settings.openai_api_key, settings.openai_base_url, settings.ai_timeout_seconds)
    with _lock:
        if _client is None or _client_key != key:
            _client = openai.OpenAI(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url or None,
                timeout=settings.ai_timeout_seconds,
                max_retries=2,
            )
            _client_key = key
        return _client


def reset() -> None:
    """Forget the connection and any pause."""
    global _client, _failures, _paused_until
    with _lock:
        _client, _failures, _paused_until = None, 0, 0.0


def _note_result(reached: bool) -> None:
    global _failures, _paused_until
    with _lock:
        _failures = 0 if reached else _failures + 1
        if _failures >= PAUSE_AFTER:
            _paused_until = time.monotonic() + PAUSE_SECONDS


def cost(model: str, input_tokens: int, output_tokens: int) -> Optional[float]:
    price = PRICES.get(re.sub(r"-\d{4}-\d{2}-\d{2}$", "", model))
    return None if price is None else round((input_tokens * price[0] + output_tokens * price[1]) / 1e6, 6)


def over_budget(db: Session) -> bool:
    """This client has used up its AI budget for the month. Everything carries on with the rules that need no AI."""
    workspace = db.get(Workspace, tenancy.required(db))
    limit = workspace.ai_budget_usd if workspace.ai_budget_usd is not None else plans.of(workspace).ai_budget_usd
    if limit is None:
        return False
    month = utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return (db.scalar(select(func.sum(AICall.cost_usd)).where(AICall.created_at >= month)) or 0) >= limit


# --- Structured output ------------------------------------------------------------------

_KEEP = {"type", "properties", "items", "anyOf", "enum", "$ref", "$defs", "description"}


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The subset of JSON Schema that strict mode accepts: every property required, nothing extra.

    An optional field is still nullable, so "required" only makes the model say null out loud.
    Limits such as maxLength are left out here and checked by pydantic when the answer arrives.
    """

    def convert(node: Any) -> Any:
        if not isinstance(node, dict):
            return node
        if "$ref" in node:  # may not have neighbours
            return {"$ref": node["$ref"]}
        if "const" in node:
            node = {**node, "enum": [node["const"]]}
        if len(node.get("allOf", ())) == 1:
            return convert(node["allOf"][0])
        result: dict[str, Any] = {}
        for key, value in node.items():
            if key not in _KEEP:
                continue
            if key in ("properties", "$defs"):
                result[key] = {name: convert(child) for name, child in value.items()}
            elif key == "anyOf":
                result[key] = [convert(child) for child in value]
            elif key == "items":
                result[key] = convert(value)
            else:
                result[key] = value
        if "properties" in result or result.get("type") == "object":
            result.setdefault("properties", {})
            result["required"] = list(result["properties"])
            result["additionalProperties"] = False
        return result

    return convert(model.model_json_schema())


# --- Calls ------------------------------------------------------------------------------


class _Unusable(Exception):
    """The service answered, but not with something we can use."""


def _user_content(user: str, images: Sequence[Image]) -> Any:
    if not images:
        return user
    return [
        {"type": "text", "text": user},
        *(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{kind};base64,{base64.b64encode(data).decode()}", "detail": "high"},
            }
            for kind, data in images
        ),
    ]


def _complete(
    db: Session,
    *,
    operation: str,
    system: str,
    user: str,
    thread_id: Optional[int],
    images: Sequence[Image] = (),
    schema: Optional[type[BaseModel]] = None,
) -> Any:
    if not enabled() or time.monotonic() < _paused_until or over_budget(db):
        return None
    model = settings.ai_model
    call = AICall(operation=operation[:60], model=model[:60], thread_id=thread_id, ok=False)
    request: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": _user_content(user, images)}],
        # Other servers mostly only know the older name.
        "max_tokens" if settings.openai_base_url else "max_completion_tokens": MAX_OUTPUT_TOKENS,
    }
    if not re.match(r"o\d|gpt-5", model):  # reasoning models refuse a temperature
        request["temperature"] = 0
    if schema is not None:
        request["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": schema.__name__.strip("_"), "strict": True, "schema": strict_schema(schema)},
        }
    result = None
    try:
        response = _get_client().chat.completions.create(**request)
        _note_result(True)
        if response.usage:
            call.input_tokens = response.usage.prompt_tokens or 0
            call.output_tokens = response.usage.completion_tokens or 0
            call.cost_usd = cost(model, call.input_tokens, call.output_tokens)
        choice = response.choices[0] if response.choices else None
        if choice is None:
            raise _Unusable("Empty answer")
        if getattr(choice.message, "refusal", None):
            raise _Unusable("The model refused")
        if choice.finish_reason in ("length", "content_filter"):
            raise _Unusable(f"Answer cut off ({choice.finish_reason})")
        content = choice.message.content or ""
        if not content.strip():
            raise _Unusable("Empty answer")
        result = content.strip() if schema is None else schema.model_validate(json.loads(content))
        call.ok = True
    except _Unusable as exc:
        call.error = str(exc)
    except ValidationError as exc:
        # Field names only: the values come from someone's mail.
        call.error = "Unexpected answer: " + ", ".join(".".join(map(str, e["loc"])) for e in exc.errors()[:5])
    except json.JSONDecodeError:
        call.error = "The answer was not valid JSON"
    except (openai.APIConnectionError, openai.AuthenticationError, openai.PermissionDeniedError) as exc:
        _note_result(False)
        call.error = type(exc).__name__
    except openai.APIStatusError as exc:
        _note_result(exc.status_code not in (429, 500, 502, 503, 504))
        call.error = f"{type(exc).__name__} ({exc.status_code})"
    except Exception as exc:
        call.error = type(exc).__name__
        log.exception("AI call %s failed", operation)
    if not call.ok:
        log.warning("AI call %s failed: %s", operation, call.error)
    db.add(call)
    return result


def complete_json(
    db: Session,
    *,
    operation: str,
    system: str,
    user: str,
    schema: type[S],
    thread_id: Optional[int] = None,
    images: Sequence[Image] = (),
) -> Optional[S]:
    """An answer that fits schema, or None. The call is logged in the caller's transaction."""
    return _complete(
        db, operation=operation, system=system, user=user, thread_id=thread_id, images=images, schema=schema
    )


TRANSCRIBE_USD_PER_MINUTE = 0.003
_VOICE_BYTES_PER_MINUTE = (
    150_000  # a WhatsApp voice message. Only to keep the budget honest, the bill may differ a little
)


def transcribe(db: Session, data: bytes, filename: str) -> Optional[str]:
    """What somebody says in a voice message, in their own language. None on any failure."""
    model = settings.ai_transcribe_model
    if not enabled() or not model or time.monotonic() < _paused_until or over_budget(db):
        return None
    call = AICall(operation="transcribe", model=model[:60], ok=False)
    text = None
    try:
        answer = _get_client().audio.transcriptions.create(model=model, file=(filename, data))
        text = (getattr(answer, "text", "") or "").strip() or None
        call.cost_usd = round(len(data) / _VOICE_BYTES_PER_MINUTE * TRANSCRIBE_USD_PER_MINUTE, 6)
        call.ok = True
    except Exception as exc:
        # Not every server that knows the models also knows this, so it says nothing about the rest being down.
        call.error = type(exc).__name__
        log.warning("Could not write out a voice message: %s", call.error)
    db.add(call)
    return text


def complete_text(
    db: Session, *, operation: str, system: str, user: str, thread_id: Optional[int] = None
) -> Optional[str]:
    return _complete(db, operation=operation, system=system, user=user, thread_id=thread_id)
