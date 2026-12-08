"""Administration commands: python -m app.cli make-admin EMAIL."""

import argparse
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import get_engine


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("make-admin", "let an account read the contact inbox"),
                       ("remove-admin", "remove that access")):
        commands.add_parser(name, help=text).add_argument("email")
    args = parser.parse_args(argv)
    with Session(get_engine(), expire_on_commit=False) as session:
        user = session.scalar(select(User).where(User.email == args.email.lower()))
        if user is None:
            print(f"no account with the email {args.email}; register it first")
            return 1
        user.is_admin = args.command == "make-admin"
        session.commit()
    print(f"{user.email}: administrator = {user.is_admin}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
