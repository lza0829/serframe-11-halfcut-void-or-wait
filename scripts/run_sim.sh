#!/bin/sh
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"
# 依据当前半截口径刷新 RTL 宏头
python3 -m harness.policy ensure-header >/dev/null
RTL="rtl/baud_gen.v rtl/parity_unit.v rtl/uart_tx.v rtl/uart_rx.v rtl/break_watch.v rtl/mid_pulse.v rtl/sticky_err.v rtl/stop_gate.v rtl/half_cut_gate.v rtl/dual_lane.v rtl/batch_lane.v rtl/uart_top.v"
iverilog -g2012 -I rtl -o "$OUT/sim.vvp" $RTL tb/tb_uart_loop.v
vvp "$OUT/sim.vvp" | tee "$OUT/sim.log"
grep -q "TB_PASS" "$OUT/sim.log"
echo "SIM_PASS" | tee -a "$OUT/sim.log"
