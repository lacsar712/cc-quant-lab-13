# -*- coding: utf-8 -*-
"""事故加载器：读取同键双扫描夹具，向测试库注入持仓与规则。"""
import json
from pathlib import Path

import pytest

from app.config import Config
from app.db import get_db

FIXTURE_PATH = Path(Config.fixtures_dir()) / "alert_double_scan.json"


@pytest.fixture
def double_scan_fixture():
    data = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    return data


def load_accident_scenario(db_path: str, scenario: dict) -> None:
    """按夹具把规则与持仓写入测试库，造出同键双扫描事故现场。"""
    with get_db(db_path) as conn:
        for key, value in scenario.get("规则", {}).items():
            conn.execute(
                """INSERT INTO 规则键值 (键, 值, 说明) VALUES (?,?,?)
                   ON CONFLICT(键) DO UPDATE SET 值=excluded.值""",
                (key, str(value), "事故夹具"),
            )
        for pos in scenario.get("仓位", []):
            conn.execute(
                """INSERT INTO 仿真仓位 (品种_id, 方向, 手数, 开仓价, 浮盈, 状态)
                   VALUES (?,?,?,?,?,'持仓')""",
                (
                    int(pos["品种_id"]),
                    pos["方向"],
                    int(pos["手数"]),
                    float(pos["开仓价"]),
                    float(pos.get("浮盈", 0.0)),
                ),
            )


async def login_admin(client) -> None:
    resp = await client.post(
        "/api/login", json={"username": "admin", "password": "123456"}
    )
    assert resp.status_code == 200
