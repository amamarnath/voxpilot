from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "vp_customers"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)


class Login(Base):
    __tablename__ = "vp_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    subject: Mapped[str] = mapped_column(ForeignKey("vp_customers.id"), index=True)
    expires: Mapped[float] = mapped_column(Float)


class CallOwner(Base):
    __tablename__ = "vp_call_owners"
    customer: Mapped[str] = mapped_column(ForeignKey("vp_customers.id"), primary_key=True)
    call_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)


class Preference(Base):
    __tablename__ = "vp_preferences"
    customer: Mapped[str] = mapped_column(ForeignKey("vp_customers.id"), primary_key=True)
    language: Mapped[str] = mapped_column(String(3))
    consent_version: Mapped[int] = mapped_column(Integer)
    expires: Mapped[float] = mapped_column(Float)


class Ticket(Base):
    __tablename__ = "vp_tickets"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    call_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    customer: Mapped[str] = mapped_column(ForeignKey("vp_customers.id"), index=True)
    reason: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(12))
    operator: Mapped[str | None] = mapped_column(String(32), nullable=True)
    version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[float] = mapped_column(Float)
    __table_args__ = (CheckConstraint("state IN ('queued','claimed','resolved')"),)


class Credential(Base):
    __tablename__ = "vp_credentials"
    subject: Mapped[str] = mapped_column(ForeignKey("vp_customers.id"), primary_key=True)
    salt: Mapped[str] = mapped_column(String(32), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)


class LoginLimit(Base):
    __tablename__ = "vp_login_limits"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    until: Mapped[float] = mapped_column(Float, nullable=False)
