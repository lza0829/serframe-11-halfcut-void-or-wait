// 止位旁路钩（止位门）：不再直通。
// strict=1 时止位采样格必须为高才放行；strict=0 时毛刺亦放行。
module stop_gate (
    input  wire strict,
    input  wire stop_level,
    output wire stop_ok
);
    assign stop_ok = strict ? (stop_level == 1'b1) : 1'b1;
endmodule
