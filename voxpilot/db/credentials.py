"""Operator-provisioned password authentication. No default managed passwords."""

import hashlib
import re
import secrets

from sqlalchemy import delete

from .models import Credential, Customer, Login, LoginLimit

MIN_PASSWORD = 12
MAX_PASSWORD = 64
WINDOW = 900
LIMIT = 5
DUMMY_SALT = "0" * 32


def hash_password(password, salt):
    return hashlib.scrypt(
        password.encode("utf-8"), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32
    ).hex()


def provision(store, alias, password, role):
    if not re.fullmatch("[a-z][a-z0-9_-]{2,31}", alias) or role not in ("customer", "operator"):
        raise ValueError("Invalid alias or role.")
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise ValueError("Password must be 12–64 characters.")
    salt = secrets.token_hex(16)
    digest = hash_password(password, salt)
    with store.session.begin() as db:
        account = db.get(Customer, alias)
        if account:
            raise ValueError("Account already exists; do not overwrite an existing identity.")
        db.add(Customer(id=alias, verified=True, role=role))
        db.flush()
        db.add(Credential(subject=alias, salt=salt, password_hash=digest, enabled=True))


def authenticate(store, alias, password, role, now):
    # A global throttle also limits attempts against unknown usernames.
    blocked = False
    accepted = False
    with store.session.begin() as db:
        if store.engine.dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        else:
            from sqlalchemy import text

            db.execute(text("SELECT pg_advisory_xact_lock(7439023)"))
        global_limit = db.get(LoginLimit, "global")
        user_key = "u:" + alias
        user_limit = db.get(LoginLimit, user_key)

        def current(row):
            return row.count if row and row.until > now else 0

        if current(global_limit) >= 30 or current(user_limit) >= LIMIT:
            blocked = True
        else:
            row = db.get(Credential, alias)
            account = db.get(Customer, alias)
            salt = row.salt if row else DUMMY_SALT
            value = hash_password(password, salt)
            accepted = bool(
                row
                and row.enabled
                and account
                and account.verified
                and account.role == role
                and secrets.compare_digest(row.password_hash, value)
            )
            if accepted:
                if user_limit:
                    db.delete(user_limit)
            else:
                for key, old in (("global", global_limit), (user_key, user_limit)):
                    # Use a fixed 15 minute window, not unbounded sliding retry.
                    db.merge(
                        LoginLimit(
                            key=key,
                            count=current(old) + 1,
                            until=old.until if old and old.until > now else now + WINDOW,
                        )
                    )
                db.execute(delete(LoginLimit).where(LoginLimit.until <= now))
    return accepted, blocked


def revoke(store, alias):
    with store.session.begin() as db:
        row = db.get(Credential, alias)
        if row is None:
            raise ValueError("Unknown managed account")
        row.enabled = False
        db.execute(delete(Login).where(Login.subject == alias))
