"""风控尺：超额拦截与告警写库。

告警重入折叠（骨签 quant-13-告警重入折叠）：
- 扫描写口按告警键 UPSERT，同键重入折叠进首警，禁止双行待处置；
- 每次扫描命中（含重入）另写重入影档，重入与首入分册留痕；
- 现行列表、处置队列、研究总览红点只读首警单警集。
"""
from __future__ import annotations

import uuid

from app.config import Config
from app.db import rows_to_list

from services import 规则 as rule_svc


def list_alerts(conn, only_open: bool = True) -> list[dict]:
    sql = (
        "SELECT id, 告警键, 级别, 类别, 摘要, 详情, 重入次数, 最近重入时间, "
        "已处置, 产生时间 FROM 风控告警"
    )
    if only_open:
        sql += " WHERE 已处置=0"
    sql += " ORDER BY id DESC"
    return rows_to_list(conn.execute(sql))


def list_reentry_shadow(conn, limit: int = 200) -> list[dict]:
    cur = conn.execute(
        """SELECT id, 告警键, 首警_id, 级别, 类别, 摘要, 重入序号, 是否重入, 归档时间
           FROM 风控告警重入影档 ORDER BY id DESC LIMIT ?""",
        (limit,),
    )
    return rows_to_list(cur)


def _archive_hit(
    conn, alert_key: str, first_id: int, level: str, category: str, summary: str
) -> None:
    """把本次扫描命中沉入影档；重入序号按同键既有行数取号。"""
    seq = conn.execute(
        "SELECT COUNT(*) c FROM 风控告警重入影档 WHERE 告警键=?",
        (alert_key,),
    ).fetchone()["c"]
    conn.execute(
        """INSERT INTO 风控告警重入影档
               (告警键, 首警_id, 级别, 类别, 摘要, 重入序号, 是否重入)
           VALUES (?,?,?,?,?,?,?)""",
        (alert_key, first_id, level, category, summary, seq, 1 if seq > 0 else 0),
    )


def raise_scan_alert(
    conn, alert_key: str, level: str, category: str, summary: str, detail: str = ""
) -> dict:
    """扫描写口：同键重入 UPSERT 折叠进首警，并向影档留一次痕。"""
    conn.execute(
        """INSERT INTO 风控告警 (告警键, 级别, 类别, 摘要, 详情, 重入次数)
           VALUES (?,?,?,?,?,0)
           ON CONFLICT(告警键) DO UPDATE SET
               级别=excluded.级别,
               类别=excluded.类别,
               摘要=excluded.摘要,
               详情=excluded.详情,
               重入次数=风控告警.重入次数+1,
               最近重入时间=datetime('now')""",
        (alert_key, level, category, summary, detail),
    )
    row = conn.execute(
        "SELECT * FROM 风控告警 WHERE 告警键=?", (alert_key,)
    ).fetchone()
    _archive_hit(conn, alert_key, row["id"], level, category, summary)
    return {k: row[k] for k in row.keys()}


def raise_alert(conn, level: str, category: str, summary: str, detail: str = "") -> dict:
    """通用写口（下单拦截等一次性事件）：每次独立成警，键不参与扫描折叠。"""
    alert_key = "event:" + uuid.uuid4().hex
    conn.execute(
        """INSERT INTO 风控告警 (告警键, 级别, 类别, 摘要, 详情)
           VALUES (?,?,?,?,?)""",
        (alert_key, level, category, summary, detail),
    )
    aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    row = conn.execute("SELECT * FROM 风控告警 WHERE id=?", (aid,)).fetchone()
    return {k: row[k] for k in row.keys()}


def dismiss_alert(conn, alert_id: int) -> bool:
    cur = conn.execute("UPDATE 风控告警 SET 已处置=1 WHERE id=?", (alert_id,))
    return cur.rowcount > 0


def check_order_guard(conn, symbol_id: int, offset: str, lots: int, open_lots: int) -> dict:
    max_lots = int(rule_svc.get_rule(conn, "max_lots", str(Config.MAX_POSITION_LOTS)))
    if offset == "开" and open_lots + lots > max_lots:
        return {
            "ok": False,
            "message": f"超过单品种上限 {max_lots} 手（当前 {open_lots}）",
        }
    daily = conn.execute(
        """SELECT COALESCE(SUM(净盈亏),0) s FROM 盈亏日结
           WHERE 交易日 = date('now')"""
    ).fetchone()["s"]
    max_loss = float(rule_svc.get_rule(conn, "max_daily_loss", str(Config.MAX_DAILY_LOSS)))
    if daily < -max_loss:
        return {"ok": False, "message": f"当日亏损已触线 {max_loss}，禁止加仓"}
    return {"ok": True}


def scan_portfolio_risk(conn) -> list[dict]:
    alerts = []
    pos = conn.execute(
        "SELECT 品种_id, SUM(手数) lots FROM 仿真仓位 WHERE 状态='持仓' GROUP BY 品种_id"
    ).fetchall()
    max_lots = int(rule_svc.get_rule(conn, "max_lots", "50"))
    for p in pos:
        if p["lots"] >= max_lots * 0.9:
            item = raise_scan_alert(
                conn,
                f"scan:仓位集中:品种#{p['品种_id']}",
                "预警",
                "仓位集中",
                f"品种#{p['品种_id']} 持仓 {p['lots']} 手接近上限",
            )
            alerts.append(item)
    float_pnl = conn.execute(
        "SELECT COALESCE(SUM(浮盈),0) s FROM 仿真仓位 WHERE 状态='持仓'"
    ).fetchone()["s"]
    if float_pnl < -20000:
        item = raise_scan_alert(
            conn,
            "scan:浮动亏损:组合",
            "预警",
            "浮动亏损",
            f"组合浮亏 {float_pnl:.2f} 元，请减仓",
        )
        alerts.append(item)
    return alerts
