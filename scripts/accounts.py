"""Local administrator-only account provisioning. Password input never echoed."""

import argparse
import os
from getpass import getpass
from pathlib import Path

from alembic import command
from alembic.config import Config

from voxpilot.config import Settings
from voxpilot.db.credentials import provision, revoke
from voxpilot.db.session import Store


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["create", "disable"])
    p.add_argument("alias")
    p.add_argument("--role", choices=["customer", "operator"])
    p.add_argument("--db", default="var/service-center-managed.sqlite")
    p.add_argument("--postgres", action="store_true", help="Use deployment URL from environment")
    args = p.parse_args()
    if args.postgres:
        os.environ["VOXPILOT_PROFILE"] = "deployment"
        settings = Settings()
        command.upgrade(Config("alembic.ini"), "head")
        store = Store.postgres(settings.database_url.get_secret_value())
    else:
        path = Path(args.db).resolve()
        allowed = Path("var").resolve()
        if not path.is_relative_to(allowed):
            p.error("Account DB must be inside project var.")
        os.environ["VOXPILOT_PROFILE"] = "persistent"
        os.environ["VOXPILOT_PERSISTENT_DB"] = str(path)
        command.upgrade(Config("alembic.ini"), "head")
        store = Store(path)
    try:
        if args.action == "create":
            if not args.role:
                p.error("--role is required")
            password = getpass("New password (hidden): ")
            if password != getpass("Confirm password: "):
                p.error("Passwords did not match.")
            provision(store, args.alias, password, args.role)
        else:
            revoke(store, args.alias)
        print("Managed account updated.")
    finally:
        store.close()


if __name__ == "__main__":
    main()
