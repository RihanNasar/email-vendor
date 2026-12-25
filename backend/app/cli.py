"""Maintenance commands: python -m app.cli <command>

seed             fill an empty database with a demo workspace
reset-password   give a user a new temporary password
openapi          print the API contract
"""

import argparse
import json
import secrets
import sys

from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.core.migrate import upgrade
from app.core.security import hash_password
from app.domain.models import Partner, Quote, Thread, User


def seed() -> int:
    from app.demo import LOGIN, PASSWORD, build

    upgrade()
    with SessionLocal() as db:
        if any(db.scalar(select(model.id).limit(1)) for model in (User, Partner, Thread, Quote)):
            print("This database already has data in it. The demo only goes into an empty one.", file=sys.stderr)
            return 1
        build(db)
        db.commit()
    print(f"Demo workspace ready. Sign in as {LOGIN} with password {PASSWORD}")
    return 0


def reset_password(login: str) -> int:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.login) == login.lower()))
        if user is None:
            print(f"No user with the login {login}", file=sys.stderr)
            return 1
        password = secrets.token_urlsafe(12)
        user.password_hash = hash_password(password)
        user.must_change_password = True
        user.active = True
        user.session_version += 1
        db.commit()
    print(f"Temporary password for {login}: {password}\nThey will be asked to choose their own when they sign in.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed", help="fill an empty database with a demo workspace")
    commands.add_parser("reset-password", help="give a user a new temporary password").add_argument("login")
    commands.add_parser("openapi", help="print the API contract")
    args = parser.parse_args()
    if args.command == "openapi":
        from app.main import app

        print(json.dumps(app.openapi(), indent=1))
        return 0
    return seed() if args.command == "seed" else reset_password(args.login)


if __name__ == "__main__":
    sys.exit(main())
