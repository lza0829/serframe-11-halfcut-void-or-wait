`timescale 1ns/1ps
`include "uart_params.vh"
`include "gen_policy.vh"
// 半截帧样本：由真实发送移位器发字，收发共用一个可掐停的节拍。
// 在数据段前部 / 中部 / 后部 / 校验位之前四处落点，把节拍掐停一段空窗
// （收发同时冻住），再恢复节拍把止位补齐——正是「半截之后补齐止位」。
//
// 期望（与 RTL 半截口径一致）：
//   * `SF_HALF_CUT_WAIT==1 等到止位：四处落点都应交出完整字节（有成品）。
//   * `SF_HALF_CUT_WAIT==0 作废无字：四处落点都不应交出合法收字（无成品）。
//   另跑一气呵成对照（case 4，不停顿），必须始终有成品。
module tb_half_cut;
    reg clk, rst_n, en;
    reg start;
    reg [7:0] din;
    reg use_par;
    wire tick;
    wire tx_line, tx_busy, tx_done;

    wire busy, done, ferr, perr, half_cut, voided;
    wire [7:0] dout;
    wire [1:0] cut_class;
    wire [1:0] cut_site;
    wire par_bit;

    baud_gen #(.DIV(`SF_BAUD_DIV)) u_baud (
        .clk(clk), .rst_n(rst_n), .enable(en), .tick(tick)
    );
    parity_unit u_par (.data(din), .odd_mode(1'b0), .parity_bit(par_bit));
    uart_tx u_tx (
        .clk(clk), .rst_n(rst_n), .tick(tick), .start(start), .data(din),
        .parity_bit(par_bit), .use_parity(use_par),
        .busy(tx_busy), .line_out(tx_line), .done(tx_done)
    );
    uart_rx #(.HALF_CUT_WAIT(`SF_HALF_CUT_WAIT)) u_rx (
        .clk(clk), .rst_n(rst_n), .tick(tick), .line_in(tx_line),
        .use_parity(use_par), .expect_odd(1'b0),
        .busy(busy), .data(dout), .frame_err(ferr), .parity_err(perr),
        .done(done), .half_cut(half_cut), .voided(voided), .cut_class(cut_class),
        .cut_site(cut_site)
    );

    initial clk = 0;
    always #1 clk = ~clk;

    reg [11:0] tick_no;
    integer fd;

    // 粘连监看：done/voided 都是单拍脉冲，粘住以便事后判读
    reg got_done, got_void, got_half;
    reg [1:0] site_rec;
    always @(posedge clk) if (rst_n) begin
        if (done)     got_done <= 1'b1;
        if (voided)   got_void <= 1'b1;
        if (half_cut) got_half <= 1'b1;
    end
    always @(posedge tick) tick_no <= tick_no + 1'b1;

    // 发一帧；cut_at_bits = 已收数据位数后掐断（-1 表示不停顿）
    task frame;
        input integer cut_at_bits;
        input integer gap_clks;
        input [7:0]   val;
        input         with_par;
        input integer idx;
        begin
            // 复位
            rst_n = 0; en = 1; start = 0; din = val; use_par = with_par;
            tick_no = 0; got_done = 0; got_void = 0; got_half = 0; site_rec = 2'd0;
            repeat (4) @(negedge clk);
            rst_n = 1;
            // 起帧
            @(negedge clk); start = 1;
            @(negedge clk); start = 0;
            // 按接收侧真实位状态掐断：cut_at_bits = -1 不停顿；
            // 否则在接收端「采样到第 cut_at_bits 位」的那个采样拍之后掐断。
            if (cut_at_bits < 0) begin
                // 不停顿（一气呵成对照）
            end else if (cut_at_bits >= 8) begin
                // 校验位之前：8 位数据收齐、接收端离开数据段后掐断
                wait (u_rx.state == 4'd3);
                @(negedge clk);
                site_rec = cut_site;
                en = 0;
                repeat (gap_clks) @(negedge clk);
                en = 1;
            end else begin
                // 数据段内某处：在接收端采样过该位后再掐断
                wait (u_rx.state == 4'd2 && u_rx.bit_idx == cut_at_bits[3:0]);
                @(posedge tick);
                @(negedge clk);
                site_rec = cut_site;
                en = 0;
                repeat (gap_clks) @(negedge clk);
                en = 1;
            end
            // 等收字或作废尘埃落定
            repeat (400) @(negedge clk);

            if (got_done)
                $display("HALF_CUT case=%0d cut_at=%0d product=1 data=%h half=%b void=%b class=%0d",
                         idx, cut_at_bits, dout, got_half, got_void, site_rec);
            else
                $display("HALF_CUT case=%0d cut_at=%0d product=0 half=%b void=%b class=%0d",
                         idx, cut_at_bits, got_half, got_void, site_rec);
            $fwrite(fd, "case=%0d cut_at=%0d product=%0d data=%h half=%b void=%b class=%0d\n",
                    idx, cut_at_bits, got_done, got_done ? dout : 8'hxx,
                    got_half, got_void, site_rec);
        end
    endtask

    initial begin
        fd = $fopen("data/runs/half_cut.txt", "w");
        // 落点按接收位位置定：
        // 数据段前部（已过 1 位）
        frame(1, 90, 8'h5A, 1'b0, 0);
        // 数据段中部（已过 4 位）
        frame(4, 90, 8'hB4, 1'b0, 1);
        // 数据段后部（已过 7 位）
        frame(7, 90, 8'hC9, 1'b0, 2);
        // 校验位之前（8 位数据收齐、校验位未到）
        frame(8, 90, 8'h3D, 1'b1, 3);
        // 一气呵成对照
        frame(-1, 0, 8'h96, 1'b1, 4);
        $fclose(fd);
        $display("HALF_CUT_TB_DONE mode_wait=%0d", `SF_HALF_CUT_WAIT);
        $finish;
    end
endmodule
