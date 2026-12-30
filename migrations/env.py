from pathlib import Path
from alembic import context
from sqlalchemy import create_engine
from voxpilot.db.models import Base
from voxpilot.config import Settings
from voxpilot.desk import Desk
from sqlalchemy.engine import URL

config = context.config
target_metadata = Base.metadata


def run():
    settings = Settings()
    if settings.profile == "deployment":
        from voxpilot.db.postgres import PostgresDesk

        desk = PostgresDesk(settings.database_url.get_secret_value())
        engine = desk.engine
    else:
        path = settings.persistent_db.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        Desk(path)
        engine = create_engine(URL.create("sqlite", database=str(path)))
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=lambda obj, name, type_, reflected, compare_to: (
                name.startswith("vp_") if type_ == "table" else True
            ),
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Use online local SQLite migration profile.")
else:
    run()
