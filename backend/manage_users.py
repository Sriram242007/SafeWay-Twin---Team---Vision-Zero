"""Manage road authority accounts from the command line.

    python -m backend.manage_users add <username>
    python -m backend.manage_users list
    python -m backend.manage_users remove <username>

There is deliberately no self-signup: whoever runs the server creates official accounts.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from backend.config import get_settings
from backend.db.user_store import UserStore
from backend.security import AUTHORITY_ROLE, hash_password

MIN_PASSWORD_LENGTH = 8


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["add", "list", "remove"])
    parser.add_argument("username", nargs="?")
    args = parser.parse_args(argv)

    store = UserStore(get_settings().sqlite_db_path)

    if args.command == "list":
        print("\n".join(store.list_usernames()) or "No accounts yet.")
        return 0

    if not args.username:
        parser.error(f"'{args.command}' needs a username")

    if args.command == "remove":
        if store.delete(args.username):
            print(f"Removed {args.username}.")
            return 0
        print(f"No such user: {args.username}", file=sys.stderr)
        return 1

    password = getpass.getpass("Password: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        print(f"Use at least {MIN_PASSWORD_LENGTH} characters.", file=sys.stderr)
        return 1
    if getpass.getpass("Repeat password: ") != password:
        print("The passwords do not match.", file=sys.stderr)
        return 1
    try:
        store.create(args.username, hash_password(password), AUTHORITY_ROLE)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Created road authority account '{args.username}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
