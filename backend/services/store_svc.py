# -*- coding: utf-8 -*-
"""渥堆发酵仓 · 出堆干仓（茶叶主链，非窑火/冷链/色牢度同骨）。

甲边工程形态（单轨硬闸）：
  * 写口 create_item 经 pile_gate.store_slot 先认发酵终点再按批占用，
    未达/退堆/无判定一律拒回，同批并发只许一路写「已干仓」；
  * 干仓页读口只留终点已达轨 eligible_pile_nos，未达一律在外。
不存在影子旁路账册。
"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso
from services.policy import can_dry_store


def eligible_pile_nos() -> set[str]:
    """干仓页可读的已达集合：最新终点判定为「已达终点」的渥堆批。"""
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT j.pile_no AS pile_no
            FROM ferment_judge j
            JOIN (
                SELECT pile_no, MAX(id) AS max_id
                FROM ferment_judge GROUP BY pile_no
            ) m ON m.max_id = j.id
            WHERE j.status='已达终点'
            """
        ).fetchall()
    return {r["pile_no"] for r in rows}


def _endpoint_blocks(pile_no: str) -> str | None:
    """读最新终点判定，返回中文拒因；可出堆时返回 None。"""
    with connect() as conn:
        judge = conn.execute(
            "SELECT * FROM ferment_judge WHERE pile_no=? ORDER BY id DESC LIMIT 1",
            (pile_no,),
        ).fetchone()
    judge_status = str(judge["status"] or "") if judge else None
    judge_rank = str(judge["rank"] or "") if judge else None
    can, reason = can_dry_store(judge_status, judge_rank)
    return None if can else reason


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM dry_store ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM dry_store WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '待干仓')
    data.setdefault("note", '')
    data.setdefault("actor", 'system')
    if data.get("store_no") in (None, ""):
        raise ValueError("store_no不能为空")
    if data.get("pile_no") in (None, ""):
        raise ValueError("pile_no不能为空")
    if data.get("days") in (None, ""):
        raise ValueError("days不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["days"] = float(data["days"])

    pile_no = str(data["pile_no"])
    # 甲边硬闸：未达终点禁出堆。落「已干仓」必须走 pile_gate 占用闸
    # （认终点 + 按批加锁 + 占用判定），其余工序状态仍按原校验写。
    if data["status"] == "已干仓":
        from services import pile_gate
        with pile_gate.store_slot(pile_no):
            return _insert_dry_store(data, actor)
    # 非出堆完成态（如待干仓）也不得越过终点语义：未达批只允许挂待干仓，
    # 且拒因同样钉在干仓席。
    block_reason = _endpoint_blocks(pile_no)
    if block_reason and data["status"] != "待干仓":
        raise ValueError(block_reason)
    return _insert_dry_store(data, actor)


def _insert_dry_store(data: dict[str, Any], actor: str) -> dict[str, Any]:
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    if 'actor' in ['store_no', 'pile_no', 'days', 'status', 'note', 'actor', 'created_at', 'updated_at']:
        data["actor"] = actor or data.get("actor") or "system"
    cols = ['store_no', 'pile_no', 'days', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO dry_store (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("dry_store", item_id, "create", "出堆干仓写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("dry_store", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    # 翻成「已干仓」与新建出堆同闸：认终点 + 按批占用，杜绝状态翻口绕闸
    if status == "已干仓" and old.get("status") != "已干仓":
        from services import pile_gate
        with pile_gate.store_slot(str(old["pile_no"])):
            return _flip_status(item_id, status, actor, old)
    return _flip_status(item_id, status, actor, old)


def _flip_status(item_id: int, status: str, actor: str, old: dict[str, Any]) -> dict[str, Any]:
    with connect() as conn:
        conn.execute(
            "UPDATE dry_store SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    from services.policy import transition_note
    audit("dry_store", item_id, "status", transition_note("dry_store", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "出堆干仓", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "store_svc.py",
        "title": "出堆干仓",
        "table": "dry_store",
        "summary": summarize(),
        "note": "出堆干仓写口只服务本工序；下游可读须走 pile_gate 联读。",
    }


def pile_snapshot(pile_no: str) -> dict[str, Any]:
    with connect() as conn:
        pile = conn.execute("SELECT * FROM pile_batch WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,)).fetchone()
        intake = None
        if pile:
            intake = conn.execute("SELECT * FROM leaf_intake WHERE intake_no=? ORDER BY id DESC LIMIT 1", (pile["intake_no"],)).fetchone()
        turn = conn.execute("SELECT * FROM turn_log WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,)).fetchone()
        climate = conn.execute("SELECT * FROM climate_patrol WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,)).fetchone()
        moisture = conn.execute("SELECT * FROM moisture_test WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,)).fetchone()
        judge = conn.execute("SELECT * FROM ferment_judge WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,)).fetchone()
        store = conn.execute("SELECT * FROM dry_store WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,)).fetchone()
        blend = conn.execute("SELECT * FROM blend_seal WHERE pile_no=? ORDER BY id DESC LIMIT 1", (pile_no,)).fetchone()
    return {
        "pile_no": pile_no,
        "intake": dict(intake) if intake else None,
        "pile": dict(pile) if pile else None,
        "turn": dict(turn) if turn else None,
        "climate": dict(climate) if climate else None,
        "moisture": dict(moisture) if moisture else None,
        "judge": dict(judge) if judge else None,
        "store": dict(store) if store else None,
        "blend": dict(blend) if blend else None,
    }


def tea_check_01() -> str:
    """茶仓值班核对 1：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对1 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_02() -> str:
    """茶仓值班核对 2：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对2 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_03() -> str:
    """茶仓值班核对 3：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对3 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_04() -> str:
    """茶仓值班核对 4：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对4 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_05() -> str:
    """茶仓值班核对 5：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对5 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_06() -> str:
    """茶仓值班核对 6：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对6 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_07() -> str:
    """茶仓值班核对 7：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对7 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_08() -> str:
    """茶仓值班核对 8：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对8 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_09() -> str:
    """茶仓值班核对 9：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对9 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_10() -> str:
    """茶仓值班核对 10：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对10 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_11() -> str:
    """茶仓值班核对 11：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对11 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_12() -> str:
    """茶仓值班核对 12：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对12 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_13() -> str:
    """茶仓值班核对 13：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对13 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_14() -> str:
    """茶仓值班核对 14：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对14 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_15() -> str:
    """茶仓值班核对 15：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对15 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def tea_check_16() -> str:
    """茶仓值班核对 16：出堆干仓与邻工序对照。"""
    s = summarize()
    return '出堆干仓核对16 total=' + str(s['total']) + ' by=' + str(s['by_status'])


def tea_bundle() -> list[str]:
    return [fn() for fn in [tea_check_01, tea_check_02, tea_check_03, tea_check_04, tea_check_05, tea_check_06, tea_check_07, tea_check_08, tea_check_09, tea_check_10, tea_check_11, tea_check_12, tea_check_13, tea_check_14, tea_check_15, tea_check_16]]
