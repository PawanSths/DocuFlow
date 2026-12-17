"""Create or upgrade the database schema: `python -m app.db.migrate` (run from backend/)."""
from alembic import command
from alembic.config import Config

from app.config import BACKEND_DIR, get_settings


def upgrade_to_head() -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    command.upgrade(cfg, "head")


if __name__ == "__main__":
    upgrade_to_head()
    print("Database is up to date:", get_settings().database_url)
