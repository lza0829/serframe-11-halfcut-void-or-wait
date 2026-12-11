#!/bin/sh
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"
# 依据当前半截口径刷新 RTL 宏头
python3 -m harness.policy ensure-header >/dev/null

RTL="rtl/baud_gen.v rtl/parity_unit.v rtl/uart_tx.v rtl/uart_rx.v rtl/break_watch.v rtl/mid_pulse.v rtl/sticky_err.v rtl/stop_gate.v rtl/half_cut_gate.v rtl/dual_lane.v rtl/batch_lane.v rtl/uart_top.v"

yosys -Q -p "
  read_verilog -I rtl $RTL
  hierarchy -check -top uart_top
  proc; opt; fsm; opt; memory; opt
  check -assert
  stat
" 2>&1 | tee "$OUT/synth.log"

if grep -E '\\$_DLATCH|\\$dlatch' "$OUT/synth.log" >/dev/null 2>&1; then
  echo "SYNTH_FAIL latch_markers_present" | tee -a "$OUT/synth.log"
  exit 1
fi

if grep -Ei "inferred latch|latches were inferred" "$OUT/synth.log" >/dev/null 2>&1; then
  echo "SYNTH_FAIL inferred_latch_wording" | tee -a "$OUT/synth.log"
  exit 1
fi

echo "SYNTH_PASS no_latch_markers" | tee -a "$OUT/synth.log"
