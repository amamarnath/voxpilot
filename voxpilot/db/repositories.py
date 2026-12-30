"""Identity and preferences never bind to an unverified spoken name."""

import hashlib
import secrets
import time
import uuid

from sqlalchemy import select, update

from .models import CallOwner, Credential, Customer, Login, Preference, Ticket

DEMO = {
    "customer-a": ("customer", "demo-a-2468"),
    "customer-b": ("customer", "demo-b-8642"),
    "operator-a": ("operator", "demo-ops-1357"),
    "operator-b": ("operator", "demo-ops-9753"),
}


class StoreError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Repository:
    def __init__(self, store, clock=time.time, *, auth_mode="demo"):
        self.store, self.clock, self.auth_mode = store, clock, auth_mode

    def seed(self):
        if self.auth_mode == "managed":
            return
        with self.store.session.begin() as db:
            for alias, (role, _) in DEMO.items():
                if not db.get(Customer, alias):
                    db.add(Customer(id=alias, verified=True, role=role))

    def login(self, alias, code, role):
        if self.auth_mode == "managed":
            from .credentials import authenticate

            accepted, blocked = authenticate(self.store, alias, code, role, self.clock())
            if blocked:
                raise StoreError(
                    429, "LOGIN_THROTTLED", "Too many failed attempts. Try again later."
                )
            if not accepted:
                raise StoreError(401, "BAD_LOGIN", "Invalid account credentials.")
        else:
            found = DEMO.get(alias)
            if not found or role != found[0] or not secrets.compare_digest(found[1], code):
                raise StoreError(401, "BAD_LOGIN", "Invalid fictional demo credentials.")
        token = secrets.token_urlsafe(32)
        with self.store.session.begin() as db:
            account = db.get(Customer, alias)
            if account is None or not account.verified or account.role != role:
                raise StoreError(401, "BAD_LOGIN", "Identity not verified.")
            # Expire stale credentials on login. Token digests only are stored.
            for row in db.scalars(select(Login).where(Login.expires <= self.clock())):
                db.delete(row)
            db.add(Login(digest=digest(token), subject=alias, expires=self.clock() + 8 * 3600))
        return token

    def identity(self, token, role):
        if not token or len(token) > 160:
            raise StoreError(401, "NO_IDENTITY", "Sign in to a fictional account.")
        with self.store.session() as db:
            row = db.get(Login, digest(token))
            account = db.get(Customer, row.subject) if row else None
            if (
                row is None
                or row.expires <= self.clock()
                or not account
                or not account.verified
                or account.role != role
            ):
                raise StoreError(401, "NO_IDENTITY", "Sign in to a fictional account.")
            if self.auth_mode == "managed":
                credential = db.get(Credential, account.id)
                if not credential or not credential.enabled:
                    raise StoreError(401, "NO_IDENTITY", "Account disabled.")
            return account.id

    def logout(self, token):
        if not token:
            return
        with self.store.session.begin() as db:
            row = db.get(Login, digest(token))
            if row:
                db.delete(row)

    def owner(self, customer, call_id):
        with self.store.session() as db:
            row = db.get(CallOwner, customer)
            if not row or row.call_id != call_id:
                raise StoreError(404, "CALL_NOT_FOUND", "Call not owned by this customer.")
            return customer

    def preference(self, customer):
        with self.store.session() as db:
            row = db.get(Preference, customer)
            return (
                {"language": row.language, "consent_version": row.consent_version}
                if row and row.expires > self.clock()
                else None
            )

    def remember(self, customer, language, consent):
        if consent is not True:
            raise StoreError(422, "CONSENT_NEEDED", "Explicit language consent required.")
        with self.store.session.begin() as db:
            previous = db.get(Preference, customer)
            version = 1 if not previous else previous.consent_version + 1
            db.merge(
                Preference(
                    customer=customer,
                    language=language,
                    consent_version=version,
                    expires=self.clock() + 30 * 86400,
                )
            )
        return {"language": language, "consent_version": version}

    def forget(self, customer):
        with self.store.session.begin() as db:
            previous = db.get(Preference, customer)
            if previous is not None:
                db.delete(previous)

    @staticmethod
    def ticket_view(t):
        return {
            "id": t.id,
            "call_id": t.call_id,
            "customer": t.customer,
            "reason": t.reason,
            "state": t.state,
            "operator": t.operator,
            "version": t.version,
            "created_at": t.created_at,
        }

    def handoff(self, customer, call_id, reason):
        self.owner(customer, call_id)
        # Serialize writers with the same SQLite transaction; unique call constraint deduplicates.
        with self.store.session() as db:
            if self.store.engine.dialect.name == "postgresql":
                from sqlalchemy import text

                db.execute(text("SELECT pg_advisory_xact_lock(7439022)"))
            else:
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            try:
                row = db.scalar(select(Ticket).where(Ticket.call_id == call_id))
                if not row:
                    row = Ticket(
                        id=uuid.uuid4().hex,
                        call_id=call_id,
                        customer=customer,
                        reason=reason,
                        state="queued",
                        operator=None,
                        version=0,
                        created_at=self.clock(),
                    )
                    db.add(row)
                    db.flush()
                result = self.ticket_view(row)
                db.commit()
                return result
            except Exception:
                db.rollback()
                raise

    def call_owners(self):
        with self.store.session() as db:
            return [
                {"customer": x.customer, "call_id": x.call_id}
                for x in db.scalars(select(CallOwner))
            ]

    def tickets(self):
        with self.store.session() as db:
            return [
                self.ticket_view(x) for x in db.scalars(select(Ticket).order_by(Ticket.created_at))
            ]

    def transition(self, ticket_id, operator, version, action):
        with self.store.session.begin() as db:
            row = db.get(Ticket, ticket_id)
            if row is None:
                raise StoreError(404, "TICKET_NOT_FOUND", "Review ticket not found.")
            if action == "claim":
                conditions = (
                    Ticket.id == ticket_id,
                    Ticket.version == version,
                    Ticket.state == "queued",
                )
                changes = {"state": "claimed", "operator": operator, "version": version + 1}
            else:
                conditions = (
                    Ticket.id == ticket_id,
                    Ticket.version == version,
                    Ticket.state == "claimed",
                    Ticket.operator == operator,
                )
                changes = {"state": "queued", "operator": None, "version": version + 1}
            result = db.execute(update(Ticket).where(*conditions).values(**changes))
            if result.rowcount != 1:
                raise StoreError(409, "TICKET_CONFLICT", "Ticket changed or not owned by operator.")
            db.refresh(row)
            return self.ticket_view(row)
