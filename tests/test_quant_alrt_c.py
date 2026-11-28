# -*- coding: utf-8 -*-
"""争用失败测：双扫描并发各写一行。

折叠后并发双请求顶扫描：两个请求几乎同时命中同一告警键，
数据库层唯一索引 + UPSERT 必须兜住竞争，首警集依然只有一行，
重入计数等于并发请求数减一。仅靠先 SELECT 再 INSERT 的应用层判重
挡不住本测试（两边都查不到首警后各插一行）。
骨签 quant-13-告警重入折叠
"""
import asyncio
import os

import pytest

from conftest_alert import double_scan_fixture, load_accident_scenario, login_admin

pytestmark = pytest.mark.asyncio


async def test_concurrent_double_scan_folds_into_single_alert(client, double_scan_fixture):
    await login_admin(client)
    scenario = double_scan_fixture["场景"][0]
    db_path = os.environ["DATABASE_PATH"]
    load_accident_scenario(db_path, scenario)

    async def one_scan():
        resp = await client.post("/api/risk/scan")
        assert resp.status_code == 200
        return await resp.get_json()

    results = await asyncio.gather(one_scan(), one_scan())

    # 两个并发扫描都应正常返回，且各自只带回折叠后的同一条首警
    returned_ids = []
    for payload in results:
        items = [i for i in payload["items"] if i["类别"] == scenario["期望类别"]]
        assert len(items) == 1
        returned_ids.append(items[0]["id"])
    assert returned_ids[0] == returned_ids[1], "并发扫描产出了两个不同告警 id"

    alerts = (await (await client.get("/api/risk/alerts")).get_json())["items"]
    target = [a for a in alerts if a["类别"] == scenario["期望类别"]]
    assert len(target) == 1, "并发双扫描各写了一行，首警集未折叠"
    assert target[0]["重入次数"] == 1, "重入标记列未记录并发重入"
