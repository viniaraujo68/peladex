from sqlmodel import SQLModel

from app.db import engine


def test_the_migrations_are_current_with_the_models():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "render_as_batch": True}
        )
        diff = compare_metadata(context, SQLModel.metadata)
    assert diff == [], f"models e migrations divergem: {diff}"
