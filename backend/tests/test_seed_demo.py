import pytest
from sqlmodel import Session, SQLModel, create_engine, func, select

from app import models
from app.db import engine
from app.security import verify_password
from scripts import seed_demo


@pytest.fixture
def output(tmp_path, monkeypatch):
    monkeypatch.setattr(seed_demo, "TEXT_OUTPUT", str(tmp_path / "demo.txt"))


def user_count(bind) -> int:
    with Session(bind) as db:
        return db.exec(select(func.count()).select_from(models.User)).one()


def test_a_plain_run_only_reports(output, capsys):
    assert seed_demo.APPLY is False
    seed_demo.main()
    assert "nothing written" in capsys.readouterr().out


def test_it_refuses_a_database_that_already_has_users(api, output, monkeypatch):
    monkeypatch.setattr(seed_demo, "APPLY", True)
    users = user_count(engine)
    with pytest.raises(SystemExit):
        seed_demo.main()
    assert user_count(engine) == users


def test_an_empty_database_gets_the_test_login(tmp_path, output, monkeypatch, capsys):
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
        assert db.exec(select(func.count()).select_from(models.Matchday)).one() > 0
