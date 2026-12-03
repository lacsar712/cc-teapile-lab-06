# -*- coding: utf-8 -*-
"""红测 R1 · store_svc 出堆写口：未达终点禁止出堆干仓（甲边硬闸，单轨）。

夹具：PILE-景迈03 发酵终点为「退堆/未达」，且种子里只有一条「待干仓」样例，
没有任何「已干仓」。偷出堆必须被拒，已干仓条数零增。
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
# 每模块独立隔离库，避免同会话内 TEAPILE_DATA 被后导入模块覆盖而串库
_DATA = Path(tempfile.gettempdir()) / "tp_f06_r1_data"
shutil.rmtree(_DATA, ignore_errors=True)
_DATA.mkdir(parents=True, exist_ok=True)
os.environ["TEAPILE_DATA"] = str(_DATA)

from db import connect  # noqa: E402
from seed import seed_data  # noqa: E402
from services import judge_svc, store_svc  # noqa: E402

PILE = "PILE-景迈03"
REACHED_PILE = "PILE-勐海01"
FRESH_REACHED = "PILE-合规新批-R1"


def _make_fresh_reached_pile() -> None:
    """造一条终点已达、但尚无任何干仓记录的干净批（对照组夹具）。"""
    from services import climate_svc, judge_svc, leaf_svc, moisture_svc, pile_svc, turn_svc

    leaf_svc.create_item(
        {"intake_no": "IN-R1", "garden": "合规山", "wet_kg": 300.0, "status": "已验收"},
        "dispatcher",
    )
    pile_svc.create_item(
        {"pile_no": FRESH_REACHED, "intake_no": "IN-R1", "target_moisture": 18.0, "status": "正式渥堆"},
        "dispatcher",
    )
    turn_svc.create_item(
        {"turn_no": "TR-R1", "pile_no": FRESH_REACHED, "gap_hours": 50.0, "status": "已翻"},
        "dispatcher",
    )
    climate_svc.create_item(
        {"patrol_no": "CL-R1", "pile_no": FRESH_REACHED, "temp_c": 50.0, "rh_pct": 75.0, "status": "已巡"},
        "dispatcher",
    )
    moisture_svc.create_item(
        {"test_no": "MS-R1", "pile_no": FRESH_REACHED, "moisture_pct": 15.0, "status": "达标"},
        "dispatcher",
    )
    judge_svc.create_item(
        {"judge_no": "JG-R1", "pile_no": FRESH_REACHED, "score": 88.0, "rank": "达标出堆", "status": "已达终点"},
        "dispatcher",
    )


@pytest.fixture(scope="module", autouse=True)
def _seed():
    seed_data()
    _make_fresh_reached_pile()
    # 夹具自检：景迈03 终点必须处于非「已达终点」，且尚无已干仓记录
    snap_judge = judge_svc.list_items()
    jm = [r for r in snap_judge if r["pile_no"] == PILE][-1]
    assert jm["status"] != "已达终点"
    assert _count_dried(PILE) == 0
    assert _count_dried(FRESH_REACHED) == 0
    yield


def _count_dried(pile_no: str) -> int:
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM dry_store WHERE pile_no=? AND status='已干仓'",
            (pile_no,),
        ).fetchone()["c"]


def test_r1_unreached_pile_cannot_write_dry_store():
    """未达偷出堆：写口须 ValueError 拒回，已干仓条数零增，拒因钉在干仓席。"""
    before = _count_dried(PILE)
    with pytest.raises(ValueError) as ei:
        store_svc.create_item(
            {"store_no": "DS-R1-偷出堆", "pile_no": PILE, "days": 3.0, "status": "已干仓"},
            "dispatcher",
        )
    # 拒因必须是发酵终点语义，钉在出堆干仓写口
    assert "终点" in str(ei.value) or "退堆" in str(ei.value)
    after = _count_dried(PILE)
    assert after == before == 0, "未达终点偷出堆竟落了已干仓账，干仓册与终点条漂开"


def test_r1_pending_judge_also_blocked_and_excluded_from_eligible_set():
    """待判（同样非已达）也须拦；干仓页改读已达集合，未达一律在外。"""
    judge_svc.create_item(
        {"judge_no": "JG-R1-待判", "pile_no": PILE, "score": 55.0, "rank": "续渥", "status": "待判"},
        "dispatcher",
    )
    before = _count_dried(PILE)
    with pytest.raises(ValueError):
        store_svc.create_item(
            {"store_no": "DS-R1-待判偷出", "pile_no": PILE, "days": 2.0, "status": "已干仓"},
            "dispatcher",
        )
    assert _count_dried(PILE) == before

    # 干仓页可读集合只留终点已达轨：未达批的干仓行不得混进可出堆集合
    eligible = store_svc.eligible_pile_nos()
    assert PILE not in eligible, "未达终点批被涂进干仓可出堆集合"
    assert REACHED_PILE in eligible
    assert FRESH_REACHED in eligible


def test_r1_reached_pile_still_allowed_once_gate_exists():
    """硬闸不得误伤：已达终点批在通过占用闸后仍可正常出堆（对照组）。"""
    from services import pile_gate

    before = _count_dried(FRESH_REACHED)
    with pile_gate.store_slot(FRESH_REACHED):
        item = store_svc.create_item(
            {"store_no": "DS-R1-合规", "pile_no": FRESH_REACHED, "days": 21.0, "status": "已干仓"},
            "dispatcher",
        )
    assert item["status"] == "已干仓"
    assert _count_dried(FRESH_REACHED) == before + 1


def test_r1_status_flip_to_dried_must_pass_same_gate():
    """状态翻口不得绕闸：未达批把「待干仓」行翻成「已干仓」同样拒回、零增。"""
    pending = [
        r for r in store_svc.list_items()
        if r["pile_no"] == PILE and r["status"] == "待干仓"
    ][0]
    before = _count_dried(PILE)
    with pytest.raises(ValueError):
        store_svc.update_status(pending["id"], "已干仓", "dispatcher")
    assert _count_dried(PILE) == before
    # 行状态保持待干仓，未被半写
    assert store_svc.get_item(pending["id"])["status"] == "待干仓"
