"""Private simulation settings; recording and external inference disabled."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VOXPILOT_", env_file=".env", extra="ignore")
    profile: Literal["local", "persistent", "deployment"] = "local"
    database_url: SecretStr | None = Field(default=None, repr=False)
    database_password_file: Path | None = Field(default=None, repr=False)
    database_host: str = "database"
    database_port: int = Field(5432, ge=1, le=65535)
    database_user: str = "voxpilot"
    database_name: str = "voxpilot"
    schedule_mode: Literal["demo", "service"] = "demo"
    auth_mode: Literal["demo", "managed"] = "demo"
    service_config: Path = Path("fixtures/service_center.json")
    persistent_db: Path = Path("var/persistent.sqlite")
    tz: Literal["Asia/Kolkata"] = "Asia/Kolkata"
    store_audio: bool = False
    allow_external: bool = False
    provider: Literal["rules", "groq"] = "rules"
    llm_model: str | None = None
    llm_key: SecretStr | None = Field(default=None, repr=False)
    llm_key_file: Path | None = Field(default=None, repr=False)
    stt: Literal["off", "local", "groq", "sarvam"] = "off"
    allow_external_audio: bool = False
    speech_model: Literal["whisper-large-v3-turbo", "whisper-large-v3"] = "whisper-large-v3"
    sarvam_key: SecretStr | None = Field(default=None, repr=False)
    sarvam_key_file: Path | None = Field(default=None, repr=False)
    tts: Literal["local_browser", "espeak", "sarvam"] = "local_browser"
    allowed_origin: str = "http://127.0.0.1:8012"
    max_json_bytes: int = Field(4096, ge=512, le=65536)
    max_sessions: int = Field(256, ge=1, le=2048)
    max_calls_per_session: int = Field(16, ge=1, le=100)

    @staticmethod
    def _secret_from_file(path):
        try:
            if not path.is_file() or path.stat().st_size > 4096:
                raise ValueError
            value = path.read_text(encoding="utf-8").strip()
            if not value or any(ch.isspace() for ch in value):
                raise ValueError
            return SecretStr(value)
        except (OSError, UnicodeError, ValueError):
            raise ValueError("Configured provider secret file is invalid.") from None

    @model_validator(mode="after")
    def local_origin(self):
        if self.database_password_file:
            from sqlalchemy.engine import URL

            if self.database_url and self.database_url.get_secret_value():
                raise ValueError("Choose either a database password file or a database URL.")
            password = self._secret_from_file(self.database_password_file).get_secret_value()
            self.database_url = SecretStr(
                URL.create(
                    "postgresql+psycopg",
                    username=self.database_user,
                    password=password,
                    host=self.database_host,
                    port=self.database_port,
                    database=self.database_name,
                ).render_as_string(hide_password=False)
            )
        for key, file in (("sarvam_key", self.sarvam_key_file), ("llm_key", self.llm_key_file)):
            if file:
                if getattr(self, key):
                    raise ValueError(
                        "Choose either a provider secret file or direct key, not both."
                    )
                setattr(self, key, self._secret_from_file(file))
        if (self.stt == "sarvam" or self.tts == "sarvam") and (
            not self.allow_external_audio or not self.sarvam_key
        ):
            raise ValueError(
                "Sarvam speech needs a dedicated key and explicit external-audio setting."
            )
        if self.stt == "groq" and (not self.allow_external_audio or not self.llm_key):
            raise ValueError("External speech requires separate permission and a dedicated key.")
        if self.auth_mode == "managed" and self.profile == "local":
            raise ValueError("Managed authentication requires a persistent profile.")
        if self.store_audio:
            raise ValueError("Audio recording is disabled.")
        u = urlsplit(self.allowed_origin)
        if (
            u.scheme not in ("http", "https")
            or u.hostname not in ("127.0.0.1", "localhost")
            or u.path
            or u.query
            or u.fragment
            or u.username
            or u.password
        ):
            raise ValueError("Use an exact local origin.")
        if "var" not in {part.lower() for part in self.persistent_db.resolve().parts}:
            raise ValueError("Persistent data must reside in a var directory.")
        if self.provider == "groq" and (
            not self.allow_external or not self.llm_key or not self.llm_model
        ):
            raise ValueError("Groq needs explicit external permission, dedicated key and model.")
        if self.profile == "deployment" and (
            not self.database_url
            or not self.database_url.get_secret_value().startswith("postgresql+psycopg://")
        ):
            raise ValueError("Deployment requires a private PostgreSQL URL.")
        return self

    @property
    def host(self):
        return urlsplit(self.allowed_origin).netloc
