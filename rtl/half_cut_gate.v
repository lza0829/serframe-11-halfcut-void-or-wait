// 半截旁路钩（半截门）：不再直通。
// 对一帧「数据/校验途中停顿、迟迟等不来止位」的判定：
//   wait_mode=1 等到止位 -> 不判作废，止位补齐后交字；
//   wait_mode=0 作废无字 -> 立即作废。
module half_cut_gate (
    input  wire half_cut,
    input  wire wait_mode,
    output wire void_now
);
    assign void_now = half_cut && !wait_mode;
endmodule
