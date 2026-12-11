`include "uart_params.vh"
`include "gen_policy.vh"
// 接收采样：找下降起位后中位采样。
//
// 半截口径（`SF_HALF_CUT_WAIT）——本模块是「半截旁路钩」与「止位旁路钩」的
// 落地点，二者均不再直通：
//   * 帧发到中途停顿：帧内节拍被掐停，两个采样拍之间的时钟数远超一个合法位宽，
//     看门狗据此置 half_cut，并给出掐断落点 cut_site
//     （0 数据段前部 / 1 中部 / 2 后部 / 3 校验位之前）。
//   * wait=1 等到止位：不打断收字，越过空窗，止位补齐且合格即交出完整字节。
//   * wait=0 作废无字：空窗一出现即作废，转入 S_DRAIN 排空，
//     永不对该帧置 done；收字与通关均判灭。
//   一气呵成的寻常帧（位间隔恒定）不会触发看门狗，收字规矩维持不变。
//
// 止位口径（`SF_STOP_STRICT，由 stop_gate 承接）：止位采样格必须为高；
// 采到低电平即记 frame_err 且不做成品。
module uart_rx #(
    parameter integer HALF_CUT_WAIT = `SF_HALF_CUT_WAIT,
    parameter integer STOP_STRICT   = `SF_STOP_STRICT,
    // 帧内两个采样拍之间允许的最大时钟数；超过即判为半截空窗。
    // DIV=4 时一个节拍仅约 4 clk，取 48 留足余量。
    parameter integer CUT_LIMIT     = 48
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       tick,
    input  wire       line_in,
    input  wire       use_parity,
    input  wire       expect_odd,
    output reg        busy,
    output reg [7:0]  data,
    output reg        frame_err,
    output reg        parity_err,
    output reg        done,
    output reg        half_cut,
    output reg        voided,
    output reg  [1:0] cut_class,
    output wire [1:0] cut_site
);
    reg [3:0]  state;
    reg [7:0]  shift;
    reg [3:0]  bit_idx;
    reg        sample_par;
    reg [16:0] tick_gap;
    reg        cut_seen;
    reg [3:0]  drain_hi;

    localparam S_IDLE  = 4'd0;
    localparam S_START = 4'd1;
    localparam S_DATA  = 4'd2;
    localparam S_PAR   = 4'd3;
    localparam S_STOP  = 4'd4;
    localparam S_DRAIN = 4'd5;

    wire calc_par = expect_odd ? ~(^shift) : ^(shift);

    // 掐断落点分档（组合、随时刻可读），供发沿线拍留可解释记录：
    // 0 数据段前部（已收 0~2 位）/ 1 中部（3~5 位）/ 2 后部（6~7 位）/
    // 3 校验位之前（已离数据段、进入校验格）。
    wire [1:0] cut_now =
        (state == S_PAR)  ? 2'd3 :
        (bit_idx <= 4'd2) ? 2'd0 :
        (bit_idx <= 4'd5) ? 2'd1 : 2'd2;
    assign cut_site = cut_now;

    wire mid_frame = (state == S_START) || (state == S_DATA) ||
                     (state == S_PAR)   || (state == S_STOP);
    // 半截守望：帧内节拍被掐停——两个采样拍之间的时钟数远超一个合法位宽。
    wire stall_now = mid_frame && !cut_seen && (tick_gap >= CUT_LIMIT);

    // 半截旁路钩（实体门，非直通）
    wire void_now;
    half_cut_gate u_half_gate (
        .half_cut(stall_now),
        .wait_mode(HALF_CUT_WAIT != 0),
        .void_now(void_now)
    );

    // 止位旁路钩（实体门，非直通）
    wire stop_ok;
    stop_gate u_stop_gate (
        .strict(STOP_STRICT != 0),
        .stop_level(line_in),
        .stop_ok(stop_ok)
    );

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state      <= S_IDLE;
            busy       <= 1'b0;
            data       <= 8'h00;
            frame_err  <= 1'b0;
            parity_err <= 1'b0;
            done       <= 1'b0;
            half_cut   <= 1'b0;
            voided     <= 1'b0;
            cut_class  <= 2'd0;
            shift      <= 8'h00;
            bit_idx    <= 4'd0;
            sample_par <= 1'b0;
            tick_gap   <= 17'd0;
            cut_seen   <= 1'b0;
            drain_hi   <= 4'd0;
        end else begin
            done     <= 1'b0;
            tick_gap <= tick ? 17'd0 : (tick_gap + 17'd1);

            // —— 半截守望：无跳变过久即判半截 ——
            if (stall_now) begin
                half_cut  <= 1'b1;
                cut_class <= cut_now;
                cut_seen  <= 1'b1;
                if (void_now) begin
                    voided    <= 1'b1;
                    frame_err <= 1'b1;
                    busy      <= 1'b0;
                    drain_hi  <= 4'd0;
                    state     <= S_DRAIN;
                end
            end

            case (state)
                S_IDLE: begin
                    busy <= 1'b0;
                    if (!line_in) begin
                        busy      <= 1'b1;
                        bit_idx   <= 4'd0;
                        cut_seen  <= 1'b0;
                        tick_gap  <= 17'd0;
                        state     <= S_START;
                    end
                end
                S_START: if (tick) begin
                    if (line_in) begin
                        frame_err <= 1'b1;
                        busy      <= 1'b0;
                        state     <= S_IDLE;
                    end else state <= S_DATA;
                end
                S_DATA: if (tick) begin
                    shift <= {line_in, shift[7:1]};
                    if (bit_idx == 4'd7) begin
                        bit_idx <= 4'd0;
                        state   <= use_parity ? S_PAR : S_STOP;
                    end else bit_idx <= bit_idx + 1'b1;
                end
                S_PAR: if (tick) begin
                    sample_par <= line_in;
                    state      <= S_STOP;
                end
                S_STOP: if (tick) begin
                    frame_err  <= ~stop_ok;
                    parity_err <= use_parity ? (sample_par != calc_par) : 1'b0;
                    if (stop_ok) begin
                        data <= shift;
                        done <= 1'b1;
                    end else begin
                        voided <= 1'b1;
                    end
                    busy  <= 1'b0;
                    state <= S_IDLE;
                end
                S_DRAIN: begin
                    // 作废后不产出任何字；线上回高（止位补齐）再回空闲。
                    if (line_in && tick) begin
                        drain_hi <= drain_hi + 1'b1;
                        if (drain_hi >= 4'd2) state <= S_IDLE;
                    end else if (!line_in) begin
                        drain_hi <= 4'd0;
                    end
                end
                default: state <= S_IDLE;
            endcase
        end
    end
endmodule
