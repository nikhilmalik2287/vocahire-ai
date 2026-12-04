"""Admin CLI.

    python -m app.cli create-admin --email you@example.com --name "Your Name"
    python -m app.cli retention
"""

from __future__ import annotations

import argparse
import asyncio
import getpass

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import CandidateProfile, User


async def create_admin(email: str, name: str, password: str) -> None:
    async with SessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == email.lower()))).scalar_one_or_none()
        if user:
            user.role = "admin"
            print(f"Promoted existing user {email} to admin.")
        else:
            user = User(email=email.lower(), full_name=name, password_hash=hash_password(password), role="admin")
            user.profile = CandidateProfile()
            db.add(user)
            print(f"Created admin {email}.")
        await db.commit()


async def retention() -> None:
    from app.api.admin import apply_retention

    async with SessionLocal() as db:
        print(await apply_retention(db))


def main() -> None:
    p = argparse.ArgumentParser(prog="vocahire")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("create-admin")
    a.add_argument("--email", required=True)
    a.add_argument("--name", default="Administrator")
    sub.add_parser("retention")
    args = p.parse_args()
    if args.cmd == "create-admin":
        pw = getpass.getpass("Password (min 8 chars, letter + number): ")
        if len(pw) < 8:
            raise SystemExit("Password too short")
        asyncio.run(create_admin(args.email, args.name, pw))
    else:
        asyncio.run(retention())


if __name__ == "__main__":
    main()
