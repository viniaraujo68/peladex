import pytest
from sqlmodel import Session, SQLModel, create_engine, func, select

from app import models
from app.db import engine
from app.security import verify_password
from scripts import seed_demo


def user_count(bind) -> int:
    with Session(bind) as db:
        return db.exec(select(func.count()).select_from(models.User)).one()


def test_a_plain_run_only_reports(capsys):
    assert seed_demo.APPLY is False
    users = user_count(engine)
    seed_demo.main()
    out = capsys.readouterr().out
    assert "25 matchdays from 2026-04-01 to 2026-09-16" in out
    assert "nothing written" in out
    assert user_count(engine) == users


def test_it_refuses_a_database_that_already_has_users(api, monkeypatch):
    monkeypatch.setattr(seed_demo, "APPLY", True)
    users = user_count(engine)
    with pytest.raises(SystemExit):
        seed_demo.main()
    assert user_count(engine) == users


def test_an_empty_database_gets_the_test_login(tmp_path, monkeypatch, capsys):
    fresh = create_engine(f"sqlite:///{tmp_path / 'seed.db'}")
    monkeypatch.setattr(seed_demo, "engine", fresh)
    monkeypatch.setattr(seed_demo, "init_db", lambda: SQLModel.metadata.create_all(fresh))
    monkeypatch.setattr(seed_demo, "APPLY", True)

    seed_demo.main()

    assert "login: teste / teste123" in capsys.readouterr().out
    with Session(fresh) as db:
        owner = db.exec(select(models.User)).one()
        assert owner.username == "teste"
        assert verify_password("teste123", owner.password_hash)
        matchdays = db.exec(select(func.count()).select_from(models.Matchday)).one()
        assert matchdays == seed_demo.WEEKS + 1
        group = db.exec(select(models.Group)).one()
        assert group.default_venue_id is not None
