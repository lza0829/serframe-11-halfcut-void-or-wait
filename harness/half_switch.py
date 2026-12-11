"""半截口径切换对拍：四处落点全部复现后，切换口径须成对互换。

对外两条验法：
- ``front_back_swap``：在 void / wait 两口径下各跑一遍半截样本，检查
  「数据段前部」与「数据段后部」两落点有无成品的结果是否成对互换。
- ``cold_restart``：清掉运行产物、重新生成 RTL 宏后再跑一遍，
  结果仍须贴合持久化的口径（冷启动不丢口径）。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from harness import policy

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"


def _run_half() -> dict[int, dict]:
    """在当前口径下跑半截样本，回 {case: row}。"""
    proc = subprocess.run(
        ["sh", str(ROOT / "scripts" / "run_half_cut.sh")],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    if proc.returncode != 0:
        return {}
    from harness import half_cut

    return {r.get("case"): r for r in half_cut.samples()}


def _product(rows: dict[int, dict], case: int) -> bool | None:
    r = rows.get(case)
    return None if r is None else bool(r.get("product"))


def front_back_swap() -> dict:
    """切换口径，确认前部(case0)/后部(case2)两落点成对互换。"""
    orig = policy.get_mode()
    try:
        policy.set_mode("void")
        void_rows = _run_half()
        policy.set_mode("wait")
        wait_rows = _run_half()
    finally:
        policy.set_mode(orig)
        # 复位后按原口径重跑，避免留下对面口径的实测
        _run_half()

    v0, v2 = _product(void_rows, 0), _product(void_rows, 2)
    w0, w2 = _product(wait_rows, 0), _product(wait_rows, 2)
    have = None not in (v0, v2, w0, w2)
    swapped = have and (v0 == (not w0)) and (v2 == (not w2))
    # 成对：void 下前/后部同为「无」，wait 下同为「有」
    paired = have and (v0 == v2) and (w0 == w2) and (v0 != w0)
    ok = bool(swapped and paired)
    return {
        "title": "半截口径对拍",
        "void_front": v0,
        "void_back": v2,
        "wait_front": w0,
        "wait_back": w2,
        "swapped": bool(swapped),
        "paired": bool(paired),
        "ok": ok,
        "lines": [
            f"作废档：前部{'有' if v0 else '无'}成品，后部{'有' if v2 else '无'}成品",
            f"等到档：前部{'有' if w0 else '无'}成品，后部{'有' if w2 else '无'}成品",
            "前部与后部在切换口径后成对互换" if ok else "前部/后部未成对互换",
        ],
    }


def cold_restart() -> dict:
    """清运行产物、重建 RTL 宏，重跑半截样本仍须贴合持久化口径。"""
    from harness import half_cut

    mode = policy.get_mode()
    expect = policy.expect_product(mode)
    # 冷启动：清掉运行产物，重建宏头
    for p in RUNS.glob("*"):
        if p.name == ".gitkeep":
            continue
        try:
            p.unlink()
        except IsADirectoryError:
            pass
    policy.ensure_header(mode)
    _run_half()
    v = half_cut.verdict()
    ok = bool(v["aligned"] and v["control_ok"])
    return {
        "title": "冷启动复核",
        "mode": mode,
        "label": policy.label(mode),
        "expected_product": expect,
        "aligned": v["aligned"],
        "ok": ok,
        "lines": [
            f"冷启动口径：{policy.label(mode)}",
            "重建宏头后四处落点仍贴合口径" if ok else "冷启动后结果偏离口径",
        ],
    }
