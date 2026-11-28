# -*- coding: utf-8 -*-
"""失败测乙：说明服务不得把重入影误标成双警（假绿防线）。

重入影沉旁路：影子归档记录每一次扫描命中（含重入），但研究总览红点、
待处置计数只认首警单警集。本测试同时钉住：
1. 说明服务 lab_overview.open_alerts 与风控首警集同源，不随影子行数膨胀；
2. 影子归档可查、且明确标记为重入，不允许把两行影档冒充两个待处置告警。

禁止单点救齐：本测试只约束说明服务与影档读面，不触碰风控列表逻辑。
骨签 quant-13-告警重入折叠
"""
import os

import pytest

from conftest_alert import double_scan_fixture, load_accident_scenario, login_admin

pytestmark = pytest.mark.asyncio


async def test_shadow_reentry_not_counted_as_two_open_alerts(client, double_scan_fixture):
    await login_admin(client)
    scenario = double_scan_fixture["场景"][1]
    db_path = os.environ["DATABASE_PATH"]
    load_accident_scenario(db_path, scenario)

    for _ in range(scenario["扫描次数"]):
        resp = await client.post("/api/risk/scan")
        assert resp.status_code == 200

    # 研究总览红点：说明服务口径，须等于首警集（1），不得数成影子两行（2）
    overview = await (await client.get("/api/overview")).get_json()
    assert overview["open_alerts"] == 1, (
        f"红点 open_alerts={overview['open_alerts']}，把重入影误标成多警"
    )

    # 影子归档可查：两次扫描命中都应留痕
    shadow = await (await client.get("/api/risk/alerts/reentry")).get_json()
    rows = [
        r for r in shadow["items"] if r["告警键"] == scenario["期望告警键"]
    ]
    assert len(rows) == scenario["期望影子行数"], "重入影档缺失，旁路归档不可查"

    # 影档必须带重入折叠标记：首入 0、重入 1，禁止把重入写成独立告警
    seq = sorted(r["重入序号"] for r in rows)
    assert seq == [0, 1]
    reentry_row = next(r for r in rows if r["重入序号"] == 1)
    assert reentry_row["是否重入"] == 1
