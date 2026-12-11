#!/bin/sh
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"

RTL="rtl/baud_gen.v rtl/parity_unit.v rtl/uart_tx.v rtl/uart_rx.v rtl/break_watch.v rtl/mid_pulse.v rtl/sticky_err.v rtl/stop_gate.v rtl/half_cut_gate.v rtl/dual_lane.v rtl/batch_lane.v rtl/uart_top.v"

# 当前口径由 harness.policy 写入 gen_policy.vh；运行前确保头已落盘。
python3 -m harness.policy ensure-header >/dev/null

iverilog -g2012 -I rtl -o "$OUT/half_cut.vvp" $RTL tb/tb_half_cut.v
vvp "$OUT/half_cut.vvp" | tee "$OUT/half_cut.log"
grep -q "HALF_CUT_TB_DONE" "$OUT/half_cut.log"
echo "HALF_CUT_RUN_DONE" | tee -a "$OUT/half_cut.log"
