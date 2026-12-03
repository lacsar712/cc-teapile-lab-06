# -*- coding: utf-8 -*-
"""红测 R2 · judge_svc 终点灯：干仓对账不得把未达涂成可出堆绿。

失败测乙盯：干仓对账灯把「未达终点」误判为可出堆（假绿）。
灯是 judge_svc 对干仓席的只读对账信号，和 store_svc 写口分开核。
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
_DATA = Path(tempfile.gettempdir()) / "tp_f06_r2_data"
shutil.rmtree(_DATA, ignore_errors=True)
_DATA.mkdir(parents=True, exist_ok=True)
os.environ["TEAPILE_DATA"] = str(_DATA)

from seed import seed_data  # noqa: E402
from services import judge_svc  # noqa: E402

UNREACHED = "PILE-景迈03"   # 退堆：未达终点
REACHED = "PILE-勐海01"     # 已达终点
NAKED = "PILE-南糯04"       # 无任何终点判定：也算未达，不得假绿


@pytest.fixture(scope="module", autouse=True)
def _seed():
    seed_data()
    yield


def test_r2_unreached_light_must_be_red_not_green():
    """退堆/未达批的终点灯必须红，且带中文拒因；绿即假绿。"""
    light = judge_svc.endpoint_light(UNREACHED)
    assert light["pile_no"] == UNREACHED
    assert light["reached"] is False, "退堆判定被终点灯涂成已达（假绿）"
    assert light["can_dry_store"] is False, "干仓对账灯把未达涂成可出堆绿"
    assert light["reason"]
    assert ("终点" in light["reason"]) or ("退堆" in light["reason"])


def test_r2_missing_judgement_is_red_not_implicit_green():
    """没有任何发酵终点记录时，灯也必须红（无记录不等于可出堆）。"""
    light = judge_svc.endpoint_light(NAKED)
    assert light["reached"] is False
    assert light["can_dry_store"] is False
    assert light["reason"]


def test_r2_reached_light_is_green():
    """对照组：已达终点灯才允许绿。"""
    light = judge_svc.endpoint_light(REACHED)
    assert light["reached"] is True
    assert light["can_dry_store"] is True


def test_r2_reconciliation_board_marks_every_unreached_pile_red():
    """整板对账：所有未达批都得挂红，景迈03 必须在红名单里且不在绿名单。"""
    board = judge_svc.dry_store_lights()
    reds = {row["pile_no"] for row in board["items"] if not row["can_dry_store"]}
    greens = {row["pile_no"] for row in board["items"] if row["can_dry_store"]}
    assert UNREACHED in reds
    assert UNREACHED not in greens
    assert NAKED in reds
    assert REACHED in greens
