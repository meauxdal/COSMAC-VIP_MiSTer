// VIPER P-1 / modified PR-40 port with a MiSTer UART output.
module vip_printer
(
	input            clk,
	input            run,
	input            enable,
	input            color_clock,
	input            q,
	input      [6:0] data,
	output           ef3_n,
	output           tx
);

// 9600 baud at 28.17024 MHz (VIP) or 28.636364 MHz (VP-590).
localparam [11:0] VIP_RELOAD = 12'd2933, COLOR_RELOAD = 12'd2982;

reg        q_d = 0;
reg        strobed = 0;
reg [11:0] reload = VIP_RELOAD, timer = 0;
reg  [3:0] bits_left = 0;
reg  [9:0] frame = '1;

wire busy = bits_left != 0;
assign ef3_n = !enable || !busy;
assign tx = frame[0];

always @(posedge clk) begin
	q_d <= q;
	if (!enable || !run || !q) strobed <= 0;
	else if (!q_d) strobed <= 1;

	if (!enable) begin
		frame <= '1;
		bits_left <= 0;
	end
	else if (busy) begin
		if (timer == 0) begin
			frame <= {1'b1, frame[9:1]};
			bits_left <= bits_left - 1'b1;
			timer <= reload;
		end
		else timer <= timer - 1'b1;
	end
	else if (run && strobed && !q && data != 0) begin
		// The port latches OUT 3. Zero leaves Q free for other uses.
		frame <= {1'b1, 1'b0, data, 1'b0};
		bits_left <= 4'd10;
		reload <= color_clock ? COLOR_RELOAD : VIP_RELOAD;
		timer <= color_clock ? COLOR_RELOAD : VIP_RELOAD;
	end
end

endmodule
