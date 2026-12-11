from __future__ import annotations

import subprocess
from pathlib import Path

from harness import (
    dual_slot,
    frame_table,
    half_cut,
    half_switch,
    policy,
    synth_parse,
    wave_parse,
)

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"


def _run(script: str) -> tuple[bool, str]:
    path = ROOT / "scripts" / script
    RUNS.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["sh", str(path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    text = ((proc.stdout or "") + chr(10) + (proc.stderr or "")).strip()
    return proc.returncode == 0, text


def catalog_view() -> dict:
    names = (ROOT / "data" / "fixtures" / "scenario_names.txt").read_text(
        encoding="utf-8"
    ).splitlines()
    return {
        "title": "线册首页",
        "summary": f"已装夹具 {len(names)} 套，覆盖回路、奇偶、节拍、断流、邻线与合装",
        "lines": [
            "本册主骨是异步成帧，不是队列满空，也不是行场像素窗。",
            "夹具只作现象样本；通关要仿真、综合晾单与页面对拍同时站住。",
        ],
        "table": {
            "headers": ["序号", "夹具"],
            "rows": [[str(i), n] for i, n in enumerate(names, 1)],
        },
        "ok": True,
    }


def run_tx_wave() -> dict:
    ok, log = _run("run_sim.sh")
    lines = [ln for ln in log.splitlines() if ln.strip()][-12:]
    # 半截落点记录：发沿线拍要能解释四处掐断落点有无成品
    _run_half()
    v = half_cut.verdict()
    rows = [
        ["回路激励", "通过" if ok else "失败"],
        ["标记", wave_parse.sim_banner()],
        ["半截口径", v["label"]],
    ]
    for r in half_cut.rows_for_page():
        rows.append([f"落点 {r[1]}（{r[0]}）", f"{r[2]}，半截={r[3]}"])
    return {
        "title": "发沿线拍",
        "summary": "发送沿与回路字节已对齐" if ok else "发沿线拍未过",
        "lines": lines or ["（无输出）"],
        "table": {"headers": ["项", "结果"], "rows": rows},
        "ok": ok,
    }


def _run_half() -> tuple[bool, str]:
    """跑半截样本（按当前口径），确保判读有新鲜实测。"""
    policy.ensure_header()
    return _run("run_half_cut.sh")


def rx_view() -> dict:
    rows = frame_table.byte_rows()
    # 收字成列要自成一路：若尚无回路实测就先跑一遍，再跑半截样本
    if not (RUNS / "sim.log").exists():
        _run("run_sim.sh")
    _run_half()
    v = half_cut.verdict()
    sim_ok = (RUNS / "sim.log").exists() and "TB_PASS" in (RUNS / "sim.log").read_text(
        encoding="utf-8", errors="replace"
    )
    ok = bool(v["aligned"] and v["control_ok"] and sim_ok)
    return {
        "title": "收字成列",
        "summary": (
            f"寻常字节列对齐；半截口径「{v['label']}」下四处落点"
            f"{'均有成品' if v['expected_product'] else '均无成品'}"
            if ok else "收字成列未过或半截结果偏离口径"
        ),
        "lines": [
            "成列只展示可读字节与过否，不甩原始结构包。",
            half_cut.summary_sentence(v),
            f"半截样本对半截帧的成品判定：{'有成品' if v['expected_product'] else '无成品'}",
        ],
        "table": {
            "headers": ["字节", "期望"],
            "rows": rows + [["—", "—"], *[["半截 " + r[1], r[2]] for r in half_cut.rows_for_page()]],
        },
        "ok": ok,
    }


def edges_view() -> dict:
    if not half_cut.ran():
        _run_half()
    v = half_cut.verdict()
    mode_label = v["label"]
    expect_txt = "有成品" if v["expected_product"] else "无成品"
    ok = bool(v["aligned"] and v["control_ok"])
    return {
        "title": "起止格位",
        "summary": (
            f"起位拉低、止位拉高是成帧边界；半截口径「{mode_label}」"
            if ok else "半截口径与实测不符"
        ),
        "lines": [
            "起位必须能在线上看到一段低电平。",
            "止位回到高电平；毛刺命运由止位门决定。",
            f"半截帧（中途停顿、后补齐止位）按「{mode_label}」处理：{expect_txt}。",
        ],
        "table": {
            "headers": ["格位", "对外观感"],
            "rows": [
                ["起位", "拉低开帧"],
                ["数据位", "低位先出"],
                ["止位", "拉高收束"],
                ["半截帧", f"{mode_label} → {expect_txt}"],
            ],
        },
        "ok": ok,
    }


def parity_view() -> dict:
    ok, log = _run("run_parity.sh")
    return {
        "title": "奇偶裁定",
        "summary": "奇偶夹具已跑通" if ok else "奇偶裁定未过",
        "lines": [ln for ln in log.splitlines() if ln.strip()][-10:] or ["（无输出）"],
        "table": {
            "headers": ["用例", "数据", "期望"],
            "rows": frame_table.parity_rows(),
        },
        "ok": ok,
    }


def baud_view() -> dict:
    ok, log = _run("run_baud.sh")
    return {
        "title": "节拍疏密",
        "summary": "节拍发生器吐沿正常" if ok else "节拍疏密未过",
        "lines": [ln for ln in log.splitlines() if ln.strip()][-8:] or ["（无输出）"],
        "ok": ok,
    }


def break_view() -> dict:
    ok, log = _run("run_break.sh")
    return {
        "title": "断流标记",
        "summary": "长拉低可记一记断流" if ok else "断流标记未过",
        "lines": [ln for ln in log.splitlines() if ln.strip()][-8:] or ["（无输出）"],
        "ok": ok,
    }


def loop_view() -> dict:
    return {
        "title": "回路对读",
        "summary": wave_parse.sim_banner(),
        "lines": [
            "发送线折回接收后，字节列必须对得上。",
            "对拍与发沿线拍、收字成列同边，缺一未完成。",
        ],
        "table": {"headers": ["序号", "夹具", "状态"], "rows": wave_parse.scenario_rows()},
        "ok": "已绿" in wave_parse.sim_banner(),
    }


def neighbor_view() -> dict:
    ok_n, log = _run("run_neighbor.sh")
    probe = dual_slot.probe_parallel()
    ok = ok_n and probe["ok"]
    return {
        "title": "邻线禁串",
        "summary": probe["note"] if ok else "邻线禁串未过",
        "lines": [
            f"甲槽：{' '.join(probe['a'])}",
            f"乙槽：{' '.join(probe['b'])}",
            *[ln for ln in log.splitlines() if ln.strip()][-6:],
        ],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["双线旁路激励", "通过" if ok_n else "失败"],
                ["双线程私有读", "分开" if probe["ok"] else "串改"],
            ],
        },
        "ok": ok,
    }


def run_synth() -> dict:
    ok, log = _run("run_synth.sh")
    status = synth_parse.synth_status()
    latch_hit = synth_parse.latch_hit(log) if log else status["latch_hit"]
    ok = ok and (not latch_hit) and ("SYNTH_PASS" in log)
    return {
        "title": "综合晾单",
        "summary": "未发现锁存器痕迹" if ok else "综合晾单未过",
        "lines": [ln for ln in log.splitlines() if ln.strip()][-10:] or status["lines"],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["综合脚本", "通过" if ok else "失败"],
                ["锁存器痕迹", "有" if latch_hit else "无"],
            ],
        },
        "ok": ok,
    }


def run_suite() -> dict:
    a = run_tx_wave()
    b = run_synth()
    c = neighbor_view()
    v = half_cut.verdict()
    claims = half_cut.page_claims(v)
    base_ok = bool(a.get("ok") and b.get("ok") and c.get("ok"))
    # 四页对拍：任两页说法相左即判不通过
    pages_ok = bool(claims["consistent"] and claims["explained"] and v["aligned"] and v["control_ok"])
    # 作废档：半截中断未见到止位，通关并卷必须判灭
    must_extinguish = (v["mode"] == "void")
    conjunction_claim = claims["通关并卷"]
    if must_extinguish:
        conj_ok = conjunction_claim == "判灭" and not v["expected_product"]
    else:
        conj_ok = conjunction_claim == "不判灭" and v["expected_product"]
    ok = bool(base_ok and pages_ok and conj_ok)
    rows = [
        ["发沿线拍", "过" if a.get("ok") else "未过"],
        ["综合晾单", "过" if b.get("ok") else "未过"],
        ["邻线禁串", "过" if c.get("ok") else "未过"],
        ["半截口径", v["label"]],
        ["四页对拍", "一致" if claims["consistent"] else "相左"],
    ]
    return {
        "title": "通关并卷",
        "summary": "仿真、综合晾单、邻线禁串与四页对拍同时站住" if ok else "通关并卷未齐",
        "lines": [
            f"发沿线拍：{'过' if a.get('ok') else '未过'}",
            f"综合晾单：{'过' if b.get('ok') else '未过'}",
            f"邻线禁串：{'过' if c.get('ok') else '未过'}",
            f"半截口径：{v['label']} → {'有成品' if v['expected_product'] else '无成品'}"
            f"（通关{'判灭' if must_extinguish else '不灭'}）",
            f"收字成列={claims['收字成列']} · 起止格位={claims['起止格位']} ·"
            f" 发沿线拍={claims['发沿线拍']} · 通关并卷={claims['通关并卷']}",
            "任两页说法相左即判不通过；缺任一页则整笔未完成。",
        ],
        "table": {"headers": ["合取项", "结果"], "rows": rows},
        "ok": ok,
    }


def half_cut_view() -> dict:
    """半截波形门：四处落点 + 对照 + 切换口径前/后部成对互换。"""
    _run_half()
    v = half_cut.verdict()
    claims = half_cut.page_claims(v)
    toggle = half_switch.front_back_swap()
    ok = bool(v["aligned"] and v["control_ok"] and claims["explained"] and toggle["ok"])
    return {
        "title": "半截波形门",
        "summary": (
            f"四处落点均已复现，口径「{v['label']}」，切换对面时前/后部成对互换"
            if ok else "半截波形门未过"
        ),
        "lines": [
            half_cut.summary_sentence(v),
            f"切换口径前部 {toggle['void_front']}→{toggle['wait_front']}，"
            f"后部 {toggle['void_back']}→{toggle['wait_back']}（0 无 / 1 有）",
            *toggle["lines"],
            "一气呵成对照始终有成品。" if v["control_ok"] else "对照样本异常。",
        ],
        "table": {
            "headers": ["落点", "口径", "有无成品"],
            "rows": half_cut.rows_for_page(),
        },
        "ok": ok,
    }


def synth_gate_view() -> dict:
    """综合晾单门：综合无锁存痕迹，且冷启动重跑半截仍贴口径。"""
    s = run_synth()
    cold = half_switch.cold_restart()
    ok = bool(s.get("ok") and cold["ok"])
    return {
        "title": "综合晾单门",
        "summary": "综合无锁存痕迹且冷启动复核贴口径" if ok else "综合晾单门未过",
        "lines": [
            f"综合晾单：{'过' if s.get('ok') else '未过'}",
            f"冷启动复核：{'过' if cold['ok'] else '未过'}（口径「{cold['label']}」）",
            *cold["lines"],
        ],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["综合晾单", "过" if s.get("ok") else "未过"],
                ["冷启动复核", "过" if cold["ok"] else "未过"],
            ],
        },
        "ok": ok,
    }


def set_policy_view(mode: str) -> dict:
    """切换半截口径并立即重跑样本，供对拍。"""
    m = policy.set_mode(mode)
    policy.ensure_header(m)
    _run_half()
    v = half_cut.verdict()
    return {
        "title": "半截口径",
        "summary": f"已切换到「{policy.label(m)}」",
        "lines": [
            f"当前口径：{policy.label(m)}（{m}）",
            half_cut.summary_sentence(v),
        ],
        "table": {
            "headers": ["落点", "有无成品"],
            "rows": [[r[1], r[2]] for r in half_cut.rows_for_page()],
        },
        "ok": bool(v["aligned"] and v["control_ok"]),
    }


def guide_view() -> dict:
    return {
        "title": "入门说明",
        "summary": "串帧观测面使用约定",
        "lines": [
            "页面只展示中文摘要、表格与短备忘，不会弹出原始结构包。",
            "先看线册首页，再按需跑发沿线拍、奇偶裁定、节拍疏密、断流标记。",
            "半截帧口径在「半截波形门」页切换：作废无字 / 等到止位，样本随口径重跑。",
            "通关并卷要求多页同时过关，且四页对半截帧的说法一致；任两页相左即不通过。",
            "半截波形门与综合晾单门必须双双过关，绝不允许只亮其中一道。",
            "菜单不用英文缩写或实验室速记词。",
        ],
        "ok": True,
    }
