from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import sessionmaker

from .models import Base


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(
            URL.create("sqlite", database=str(self.path)), connect_args={"timeout": 5}
        )

        @event.listens_for(self.engine, "connect")
        def configure(db, _record):
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA busy_timeout=5000")

        self.session = sessionmaker(self.engine, expire_on_commit=False)

    @classmethod
    def postgres(cls, url):
        store = cls.__new__(cls)
        store.engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=0,
            pool_timeout=3,
            connect_args={"connect_timeout": 3},
        )
        store.session = sessionmaker(store.engine, expire_on_commit=False)
        return store

    def init(self):
        # Used by local tests; production-like local setup applies Alembic first.
        Base.metadata.create_all(self.engine)

    def close(self):
        self.engine.dispose()
