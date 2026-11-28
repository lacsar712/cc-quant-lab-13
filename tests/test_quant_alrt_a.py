# -*- coding: utf-8 -*-
"""失败测甲：同键告警双行待处置。

夹具造事故：同键告警连续两次扫描。当前实现每次扫描无条件 INSERT，
风控告警表长出两行同键待处置告警，处置队列双计。
折叠上线后本测试转绿：首警集只允许一行待处置，重入折叠进首警。
骨签 quant-13-告警重入折叠
"""
import os

import pytest

from conftest_alert import double_scan_fixture, load_accident_scenario, login_admin

pytestmark = pytest.mark.asyncio


async def test_same_key_alert_single_open_row_after_double_scan(client, double_scan_fixture):
    await login_admin(client)
    scenario = double_scan_fixture["场景"][0]
    db_path = os.environ["DATABASE_PATH"]
    load_accident_scenario(db_path, scenario)

    for _ in range(scenario["扫描次数"]):
        resp = await client.post("/api/risk/scan")
        assert resp.status_code == 200

    alerts = (await (await client.get("/api/risk/alerts")).get_json())["items"]
    target = [a for a in alerts if a["类别"] == scenario["期望类别"]]

    # 同键告警重入须折叠进首警：禁止双行待处置
    assert len(target) == 1, f"同键告警出现 {len(target)} 行待处置，重入未折叠"
    assert target[0]["已处置"] == 0
