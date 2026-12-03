# -*- coding: utf-8 -*-
"""渥堆联读闸：跨表只读拼装，不替代各工序写口。"""
from __future__ import annotations
import threading
from contextlib import contextmanager
from typing import Any
from db import connect
from services.ferment_rules import readiness_from_snapshot
from services.policy import can_dry_store

# 同批出堆占用锁：两名仓管同窗并写出堆，临界区只放一路。
_STORE_LOCKS: dict[str, threading.RLock] = {}
_STORE_LOCKS_GUARD = threading.Lock()


def _store_lock(pile_no: str) -> threading.RLock:
    with _STORE_LOCKS_GUARD:
        lock = _STORE_LOCKS.get(pile_no)
        if lock is None:
            lock = threading.RLock()
            _STORE_LOCKS[pile_no] = lock
        return lock


@contextmanager
def store_slot(pile_no: str):
    """出堆干仓占用闸：先认发酵终点，再按批加锁并做已干仓占用判定。

    未达/退堆/无判定 → ValueError 拒回，不进临界区；
    同批已有「已干仓」在账 → 占用拒回，杜绝并发叠双份。
    """
    if not pile_no:
        raise ValueError("pile_no不能为空")
    with connect() as conn:
        judge = conn.execute(
            "SELECT * FROM ferment_judge WHERE pile_no=? ORDER BY id DESC LIMIT 1",
            (pile_no,),
        ).fetchone()
        judge_status = str(judge["status"] or "") if judge else None
        judge_rank = str(judge["rank"] or "") if judge else None
        can, reason = can_dry_store(judge_status, judge_rank)
        if not can:
            raise ValueError(reason)
    lock = _store_lock(pile_no)
    lock.acquire()
    try:
        with connect() as conn:
            occupied = conn.execute(
                "SELECT COUNT(*) AS c FROM dry_store WHERE pile_no=? AND status='已干仓'",
                (pile_no,),
            ).fetchone()["c"]
        if occupied:
            raise ValueError(f"渥堆批 {pile_no} 已占用出堆干仓，禁止重复出堆")
        yield
    finally:
        lock.release()


def _row(conn, sql: str, args: tuple = ()) -> Any:
    return conn.execute(sql, args).fetchone()


def snapshot(pile_no: str) -> dict[str, Any]:
    with connect() as conn:
        pile = _row(conn, "SELECT * FROM pile_batch WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,))
        intake = None
        if pile:
            intake = _row(
                conn,
                "SELECT * FROM leaf_intake WHERE intake_no=? ORDER BY id DESC LIMIT 1",
                (pile["intake_no"],),
            )
        turn = _row(conn, "SELECT * FROM turn_log WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,))
        climate = _row(conn, "SELECT * FROM climate_patrol WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,))
        moisture = _row(conn, "SELECT * FROM moisture_test WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,))
        judge = _row(conn, "SELECT * FROM ferment_judge WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,))
        store = _row(conn, "SELECT * FROM dry_store WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,))
        blend = _row(conn, "SELECT * FROM blend_seal WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,))
        turn_count = conn.execute(
            "SELECT COUNT(*) AS c FROM turn_log WHERE pile_no=? AND status='已翻'", (pile_no,)
        ).fetchone()["c"]
    snap = {
        "pile_no": pile_no,
        "intake": dict(intake) if intake else None,
        "pile": dict(pile) if pile else None,
        "turn": dict(turn) if turn else None,
        "climate": dict(climate) if climate else None,
        "moisture": dict(moisture) if moisture else None,
        "judge": dict(judge) if judge else None,
        "store": dict(store) if store else None,
        "blend": dict(blend) if blend else None,
        "turn_count": int(turn_count or 0),
    }
    snap["readiness"] = readiness_from_snapshot(snap)
    return snap


def triage() -> dict[str, Any]:
    """只读阻断提示队列（页面可见中文）。"""
    hints: list[dict[str, str]] = []
    with connect() as conn:
        for row in conn.execute("SELECT * FROM leaf_intake WHERE status='待验收'").fetchall():
            hints.append({"kind": "鲜叶待验收", "ref": row["intake_no"], "text": "待验收鲜叶不得立正式渥堆批、不得开温湿巡检"})
        for row in conn.execute("SELECT * FROM pile_batch WHERE status='试堆'").fetchall():
            hints.append({"kind": "试堆", "ref": row["pile_no"], "text": "试堆禁开翻堆"})
        for row in conn.execute("SELECT * FROM pile_batch WHERE status='正式渥堆'").fetchall():
            hints.append({"kind": "正式渥堆", "ref": row["pile_no"], "text": "正式渥堆档禁回改试堆；进行中禁改目标含水工艺档"})
        for row in conn.execute("SELECT * FROM pile_batch WHERE status='已出堆'").fetchall():
            hints.append({"kind": "已出堆", "ref": row["pile_no"], "text": "已出堆禁回退渥堆中"})
        for row in conn.execute("SELECT * FROM climate_patrol WHERE status='未巡'").fetchall():
            hints.append({"kind": "温湿未巡", "ref": row["pile_no"], "text": "温湿未巡不得抽水分"})
        for row in conn.execute("SELECT * FROM moisture_test WHERE status='未测'").fetchall():
            hints.append({"kind": "水分未测", "ref": row["pile_no"], "text": "水分未测不得判发酵终点"})
        for row in conn.execute("SELECT * FROM ferment_judge WHERE status='退堆'").fetchall():
            hints.append({"kind": "退堆", "ref": row["pile_no"], "text": "退堆判定不得封存拼配样"})
        for row in conn.execute("SELECT * FROM ferment_judge WHERE status!='已达终点' OR status IS NULL").fetchall():
            if row["status"] == "退堆":
                continue
            hints.append({"kind": "终点未达", "ref": row["pile_no"], "text": "发酵未达终点禁出堆干仓"})
        # 无任何「已达终点」判定的渥堆批同样视为终点未达，无记录不得静默放行
        reached = {
            r["pile_no"] for r in conn.execute(
                "SELECT DISTINCT pile_no FROM ferment_judge WHERE status='已达终点'"
            ).fetchall()
        }
        hinted = {h["ref"] for h in hints if h["kind"] == "终点未达"}
        for row in conn.execute("SELECT DISTINCT pile_no FROM pile_batch").fetchall():
            pno = row["pile_no"]
            if pno not in reached and pno not in hinted:
                hints.append({"kind": "终点未达", "ref": pno, "text": "发酵未达终点禁出堆干仓"})
        for row in conn.execute("SELECT * FROM dry_store WHERE status!='已干仓'").fetchall():
            hints.append({"kind": "未干仓", "ref": row["pile_no"], "text": "未干仓禁立拼配样"})
        for row in conn.execute("SELECT * FROM blend_seal WHERE status='草稿拼配'").fetchall():
            hints.append({"kind": "草稿拼配", "ref": row["blend_no"], "text": "草稿拼配不得冒充已封存"})
        for row in conn.execute("SELECT * FROM blend_seal WHERE status='已封存'").fetchall():
            hints.append({"kind": "已封存", "ref": row["blend_no"], "text": "已封存禁回改草稿拼配"})
    return {"count": len(hints), "items": hints[:80]}


def board() -> dict[str, Any]:
    """仓内主链看板：按渥堆批汇总 readiness。"""
    with connect() as conn:
        piles = conn.execute("SELECT pile_no, status FROM pile_batch ORDER BY id").fetchall()
    cards = []
    for p in piles:
        snap = snapshot(p["pile_no"])
        cards.append({
            "pile_no": p["pile_no"],
            "status": p["status"],
            "blocked_count": snap["readiness"]["blocked_count"],
            "summary_zh": snap["readiness"]["summary_zh"],
        })
    return {"count": len(cards), "items": cards}
