from sqlalchemy.orm import Session

from app.automation.registry import AGENTS
from app.core import tenancy
from app.domain.models import AgentConfig


def mode(db: Session, key: str) -> str:
    row = db.get(AgentConfig, (tenancy.required(db), key))
    return row.mode if row and row.mode in AGENTS[key].allowed_modes else AGENTS[key].default_mode


def options(db: Session, key: str) -> dict[str, float]:
    row = db.get(AgentConfig, (tenancy.required(db), key))
    return {**AGENTS[key].options, **((row.options or {}) if row else {})}


def save(db: Session, key: str, *, mode_: str | None = None, options_: dict[str, float] | None = None) -> None:
    spec = AGENTS[key]
    if mode_ is not None and mode_ not in spec.allowed_modes:
        raise ValueError(f"{spec.name} cannot be set to {mode_}")
    unknown = set(options_ or {}) - set(spec.options)
    if unknown:
        raise ValueError(f"Unknown option: {', '.join(sorted(unknown))}")
    if any(v < 0 or v > 1000 for v in (options_ or {}).values()):
        raise ValueError("Options must be between 0 and 1000")
    row = db.get(AgentConfig, (tenancy.required(db), key))
    if row is None:
        row = AgentConfig(key=key, mode=spec.default_mode, options={})
        db.add(row)
    if mode_ is not None:
        row.mode = mode_
    if options_:
        row.options = {**(row.options or {}), **options_}
    db.flush()
