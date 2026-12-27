"""Uses DATABASE_URL from the application settings, so SQLite and PostgreSQL share one set of migrations."""
from alembic import context

from app.core.config import get_settings
from app.core.database import build_engine
from app.models import Base
from app.models.base import UTCDateTime

target_metadata = Base.metadata


def render_item(type_, obj, _ctx):
    """Keep migrations free of application imports."""
    return "sa.DateTime(timezone=True)" if type_ == "type" and isinstance(obj, UTCDateTime) else False


def run(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=connection.dialect.name == "sqlite",
                      compare_type=True, render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(url=get_settings().database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with build_engine(get_settings().database_url).connect() as conn:
        run(conn)
