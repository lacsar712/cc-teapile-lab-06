# -*- coding: utf-8 -*-
"""红测 R3 · pile_gate 占用锁：同一批两名仓管并发抢出堆，只许一个成功。

失败测盯：两路并发都写出已干仓（叠双份）。锁归 pile_gate 管，
store_svc 写口（R1）与 judge_svc 终点灯（R2）不替它兜底。
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
_DATA = Path(tempfile.gettempdir()) / "tp_f06_r3_data"
shutil.rmtree(_DATA, ignore_errors=True)
_DATA.mkdir(parents=True, exist_ok=True)
os.environ["TEAPILE_DATA"] = str(_DATA)

from db import connect  # noqa: E402
from seed import seed_data  # noqa: E402
from services import pile_gate, store_svc  # noqa: E402

PILE = "PILE-景迈03"
REACHED = "PILE-勐海01"
FRESH_REACHED = "PILE-合规新批-R3"


def _make_fresh_reached_pile() -> None:
    """造一条终点已达、尚无干仓记录的干净批，专供并发抢占。"""
    from services import climate_svc, judge_svc, leaf_svc, moisture_svc, pile_svc, turn_svc

    leaf_svc.create_item(
        {"intake_no": "IN-R3", "garden": "合规山", "wet_kg": 320.0, "status": "已验收"},
        "dispatcher",
    )
    pile_svc.create_item(
        {"pile_no": FRESH_REACHED, "intake_no": "IN-R3", "target_moisture": 18.0, "status": "正式渥堆"},
        "dispatcher",
    )
    turn_svc.create_item(
        {"turn_no": "TR-R3", "pile_no": FRESH_REACHED, "gap_hours": 52.0, "status": "已翻"},
        "dispatcher",
    )
    climate_svc.create_item(
        {"patrol_no": "CL-R3", "pile_no": FRESH_REACHED, "temp_c": 51.0, "rh_pct": 77.0, "status": "已巡"},
        "dispatcher",
    )
    moisture_svc.create_item(
        {"test_no": "MS-R3", "pile_no": FRESH_REACHED, "moisture_pct": 14.5, "status": "达标"},
        "dispatcher",
    )
    judge_svc.create_item(
        {"judge_no": "JG-R3", "pile_no": FRESH_REACHED, "score": 90.0, "rank": "达标出堆", "status": "已达终点"},
        "dispatcher",
    )


@pytest.fixture(scope="module", autouse=True)
def _seed():
    seed_data()
    _make_fresh_reached_pile()
    assert _count_dried(FRESH_REACHED) == 0
    yield


def _count_dried(pile_no: str) -> int:
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM dry_store WHERE pile_no=? AND status='已干仓'",
            (pile_no,),
        ).fetchone()["c"]


def test_r3_guard_rejects_unreached_pile():
    """占用闸先认终点：未达批直接拒，不进临界区。"""
    with pytest.raises(ValueError):
        with pile_gate.store_slot(PILE):
            store_svc.create_item(
                {"store_no": "DS-R3-未达", "pile_no": PILE, "days": 1.0, "status": "已干仓"},
                "dispatcher",
            )
    assert _count_dried(PILE) == 0


def test_r3_concurrent_two_keepers_only_one_succeeds():
    """两名仓管同窗并发对已达批写出堆：只许一路成功，已干仓只增一条。"""
    base = _count_dried(FRESH_REACHED)
    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    outcomes_lock = threading.Lock()

    def keeper(store_no: str) -> None:
        barrier.wait()  # 两路同时撞闸
        try:
            with pile_gate.store_slot(FRESH_REACHED):
                store_svc.create_item(
                    {"store_no": store_no, "pile_no": FRESH_REACHED, "days": 10.0, "status": "已干仓"},
                    "dispatcher",
                )
            with outcomes_lock:
                outcomes.append("ok:" + store_no)
        except ValueError as e:
            with outcomes_lock:
                outcomes.append("reject:" + str(e))

    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(keeper, "DS-R3-A"), ex.submit(keeper, "DS-R3-B")]
        for f in futs:
            f.result(timeout=30)

    oks = [o for o in outcomes if o.startswith("ok:")]
    rejects = [o for o in outcomes if o.startswith("reject:")]
    assert len(oks) == 1, f"同批并发出堆成功数应为1，实际 {len(oks)}：{outcomes}"
    assert len(rejects) == 1, f"同批并发应有一路被占用闸拒回，实际 {outcomes}"
    assert _count_dried(FRESH_REACHED) == base + 1, "已干仓叠双份"


def test_r3_second_write_after_release_remains_blocked_by_occupancy():
    """串行第二写也须被占用判定拦住：同批只允许一条已干仓在账。"""
    before = _count_dried(FRESH_REACHED)
    with pytest.raises(ValueError):
        with pile_gate.store_slot(FRESH_REACHED):
            store_svc.create_item(
                {"store_no": "DS-R3-重复", "pile_no": FRESH_REACHED, "days": 9.0, "status": "已干仓"},
                "dispatcher",
            )
    assert _count_dried(FRESH_REACHED) == before
