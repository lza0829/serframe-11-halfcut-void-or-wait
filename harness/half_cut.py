"""半截帧判定：四页对拍的唯一事实源。

四页（收字成列 / 起止格位 / 通关并卷 / 发沿线拍）都从这里取半截口径，
保证「对半截帧算不算成品」的结论在任两页之间一致；任两页相左即判不通过。

样本来源：``scripts/run_half_cut.sh`` 产出的 ``data/runs/half_cut.txt``，
逐行形如::

    case=0 cut_tick=2 product=0 data=xx half=1 void=1 class=0

``product`` 是该落点「有无成品」的实测值；``class`` 是掐断落点
（0 前部 / 1 中部 / 2 后部 / 3 校验之前）。
"""

from __future__ import annotations

from pathlib import Path

from harness import policy

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
HALF_LOG = RUNS / "half_cut.txt"
HALF_STDLOG = RUNS / "half_cut.log"

# 四个掐断落点：数据段前部 / 中部 / 后部 / 校验位之前
CUT_SITES = ["数据段前部", "数据段中部", "数据段后部", "校验位之前"]
CONTROL_CASE = 4  # 一气呵成对照样本

SITE_FROM_CLASS = {0: "数据段前部", 1: "数据段中部", 2: "数据段后部", 3: "校验位之前"}


def _parse_line(ln: str) -> dict | None:
    ln = ln.strip()
    if not ln.startswith("case="):
        return None
    out: dict = {}
    for tok in ln.split():
        if "=" not in tok:
            continue
        k, v = tok.split("=", 1)
        try:
            out[k] = int(v, 16) if v.startswith("0x") else int(v, 0)
        except ValueError:
            try:
                out[k] = int(v, 16)
            except ValueError:
                out[k] = v
    return out


def samples() -> list[dict]:
    """读取半截样本实测；缺文件返回空表。"""
    if not HALF_LOG.exists():
        return []
    rows = []
    for ln in HALF_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        r = _parse_line(ln)
        if r:
            rows.append(r)
    return rows


def ran() -> bool:
    return HALF_LOG.exists() and bool(samples())


def cut_rows() -> list[dict]:
    return [r for r in samples() if r.get("case") != CONTROL_CASE]


def control_row() -> dict | None:
    for r in samples():
        if r.get("case") == CONTROL_CASE:
            return r
    return None


def observed_product() -> dict:
    """把「半截样本有无成品」汇总成一个口径无关的实测结论。

    * 四处掐断落点是否一致地有/无成品；
    * 若一致，回 ``all``、``none``；不一致回 ``mixed``；未跑回 ``none_run``。
    """
    rows = cut_rows()
    if not rows:
        return {"state": "none_run", "products": [], "consistent": False}
    products = [bool(r.get("product")) for r in rows]
    if all(products):
        state = "all"
    elif not any(products):
        state = "none"
    else:
        state = "mixed"
    return {
        "state": state,
        "products": products,
        "consistent": state in ("all", "none"),
    }


def verdict() -> dict:
    """当前口径下的半截判定，供四页统一引用。

    返回字段：
      mode/label        当前口径
      expected_product  该口径期望半截样本有无成品
      observed          实测汇总
      aligned           实测 == 期望（四落点一致且与口径相符）
      flipped_on_toggle 前部/后部两落点在切换口径后是否成对互换（由 toggle 校验填）
    """
    mode = policy.get_mode()
    expect = policy.expect_product(mode)
    obs = observed_product()
    aligned = ran() and obs["consistent"] and (obs["state"] == ("all" if expect else "none"))
    return {
        "mode": mode,
        "label": policy.label(mode),
        "expected_product": expect,
        "observed": obs,
        "aligned": aligned,
        "control_ok": _control_ok(),
    }


def _control_ok() -> bool:
    c = control_row()
    return bool(c and c.get("product") == 1)


def rows_for_page() -> list[list[str]]:
    """四落点 + 对照的逐行表，各页共用同一份结论。"""
    rows = []
    for r in cut_rows():
        site = SITE_FROM_CLASS.get(r.get("class", -1), CUT_SITES[r.get("case", 0)] if r.get("case", 0) < 4 else "—")
        rows.append([
            f"case{r.get('case')}",
            site,
            "有成品" if r.get("product") else "无成品",
            "是" if r.get("half") else "否",
        ])
    c = control_row()
    if c:
        rows.append([
            "对照",
            "一气呵成",
            "有成品" if c.get("product") else "无成品",
            "否",
        ])
    return rows


def summary_sentence(v: dict | None = None) -> str:
    v = v or verdict()
    if not ran():
        return "尚未跑半截样本"
    if not v["observed"]["consistent"]:
        return "四处掐断落点成品不一，需复查"
    if v["aligned"]:
        return f"半截口径「{v['label']}」下四处落点均为{'有' if v['expected_product'] else '无'}成品，与口径相符"
    return f"半截口径「{v['label']}」要求{'有' if v['expected_product'] else '无'}成品，实测不符"


def page_claims(v: dict | None = None) -> dict:
    """四页对半截帧「算不算成品」各自给出的说法，用于交叉比对。

    * 收字成列：只认 aligned（实测贴口径）才算给出结论。
    * 起止格位：由口径推出的成品有无。
    * 通关并卷：半截作废档必须判灭；等到档只要求常规帧过关。
    * 发沿线拍：由四处落点记录推出的成品有无。
    四者须一致；且发沿线拍的记录必须能解释成品有无（落点齐全）。
    """
    v = v or verdict()
    has = v["observed"]["consistent"]
    product = v["expected_product"]
    # 收字成列的说法：实测一致时取实测，否则「未定」
    rx = ("有成品" if v["observed"]["state"] == "all" else "无成品") if has else "未定"
    # 起止格位的说法：直接由口径推出
    edges = "有成品" if product else "无成品"
    # 通关并卷：作废档判灭；等到档跟随常规对拍
    if product:
        conj = "不判灭"
    else:
        conj = "判灭"
    # 发沿线拍：由记录推出（四处落点齐全且一致）
    explained = len(cut_rows()) >= 4 and has
    txw = ("有成品" if v["observed"]["state"] == "all" else "无成品") if explained else "记录不全"
    return {
        "收字成列": rx,
        "起止格位": edges,
        "通关并卷": conj,
        "发沿线拍": txw,
        "explained": explained,
        "consistent": has and len({rx, edges, txw}) == 1,
    }

