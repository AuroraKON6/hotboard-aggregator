"""测试夹具：全部使用固定数据与临时 SQLite，不调用任何真实外部服务。"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"
_TEST_DB_PATH = Path(__file__).parent / "_test.db"

# 必须在导入 app 之前设置，保证测试使用独立的临时数据库
os.environ["ECT_DATABASE_URL"] = "sqlite:///" + str(_TEST_DB_PATH.as_posix())
os.environ["ECT_HOTBOARD_BASE_URL"] = "http://hotboard.test"
os.environ["ECT_HOTBOARD_BEARER_TOKEN"] = "test-token"
# 测试一律离线：不调用真实外部服务（GDELT 指向测试地址，LLM 不配置）
os.environ["ECT_GDELT_BASE_URL"] = "http://gdelt.test/api/doc"
# 默认测试配置关闭 gdelt（GDELT 专项测试用 respx 单独覆盖），保证完全离线
os.environ["ECT_PROVIDERS"] = "local,manual"
os.environ["ECT_LLM_BASE_URL"] = ""
os.environ["ECT_LLM_API_KEY"] = ""
os.environ["ECT_LLM_MODEL"] = ""


@pytest.fixture(scope="session")
def fixture_payload() -> dict:
    """固定的热榜响应（首次抓取）。"""
    return json.loads((FIXTURES_DIR / "hotboard_latest_combined.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def fixture_payload_changed() -> dict:
    """内容变化后的热榜响应（第二次抓取）。"""
    return json.loads((FIXTURES_DIR / "hotboard_latest_changed.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def test_engine():
    from app.database import engine

    return engine


@pytest.fixture(scope="session")
def setup_database(test_engine):
    """会话级建表（与 Alembic 基线一致的应用层建表，测试不依赖 alembic CLI）。"""
    from app.database import Base
    from app import models  # noqa: F401

    if _TEST_DB_PATH.exists():
        _TEST_DB_PATH.unlink()
    Base.metadata.create_all(test_engine)
    yield test_engine
    Base.metadata.drop_all(test_engine)


@pytest.fixture(autouse=True)
def _clean_tables(setup_database):
    """每个用例从空表开始，保证用例之间完全隔离。"""
    from sqlalchemy import text

    from app.database import Base, SessionLocal

    session = SessionLocal()
    try:
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(text(f'DELETE FROM "{table.name}"'))
        session.commit()
    finally:
        session.close()


@pytest.fixture()
def db(setup_database):
    """每个用例一个事务，用例结束回滚，保持用例隔离。"""
    from app.database import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def client(setup_database):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c
