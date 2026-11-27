// PAiA EK-2 drum option wired to the VIP I/O port (Supersound manual fig. 4).
// OUT 3 bits 0-3 select active-low clave, conga, snare and heavy bass;
// bit 7 is the strike pulse. The VIP wiring does not connect the other drums.

module paia_ek2
(
	input               clk,
	input               ce,
	input               run,
	input               enable,
	input         [7:0] data,
	output signed [8:0] audio
);

reg        strike_d = 0;
reg [9:0]  decay_div = 0;
reg [23:0] bass_phase = 0, conga_phase = 0, clave_phase = 0;
reg [7:0]  bass_env = 0, conga_env = 0, snare_env = 0, clave_env = 0;
reg [15:0] noise = 16'h1;

wire strike = enable && run && data[7] && !strike_d;

always @(posedge clk) begin
	strike_d <= enable && run && data[7];

	if (!run || !enable) begin
		decay_div   <= 0;
		bass_phase  <= 0;
		conga_phase <= 0;
		clave_phase <= 0;
		bass_env    <= 0;
		conga_env   <= 0;
		snare_env   <= 0;
		clave_env   <= 0;
		noise       <= 16'h1;
	end
	else begin
		if (ce) begin
			bass_phase  <= bass_phase + 24'd600;
			conga_phase <= conga_phase + 24'd1718;
			clave_phase <= clave_phase + 24'd14308;
			noise       <= {noise[14:0], noise[15] ^ noise[13] ^ noise[12] ^ noise[10]};

			if (&decay_div) begin
				decay_div <= 0;
				if (bass_env != 0)  bass_env  <= bass_env - 1'd1;
				if (conga_env > 2) conga_env <= conga_env - 2'd2;
				else conga_env <= 0;
				if (snare_env > 3) snare_env <= snare_env - 2'd3;
				else snare_env <= 0;
				if (clave_env > 6) clave_env <= clave_env - 3'd6;
				else clave_env <= 0;
			end
			else decay_div <= decay_div + 1'd1;
		end

		if (strike) begin
			if (!data[0]) clave_env <= 8'hFF;
			if (!data[1]) conga_env <= 8'hFF;
			if (!data[2]) snare_env <= 8'hFF;
			if (!data[3]) bass_env <= 8'hFF;
		end
	end
end

wire [7:0] bass_ramp  = bass_phase[23]  ? ~bass_phase[22:15]  : bass_phase[22:15];
wire [7:0] conga_ramp = conga_phase[23] ? ~conga_phase[22:15] : conga_phase[22:15];
wire [7:0] clave_ramp = clave_phase[23] ? ~clave_phase[22:15] : clave_phase[22:15];
wire signed [7:0] bass_wave  = $signed(bass_ramp ^ 8'h80);
wire signed [7:0] conga_wave = $signed(conga_ramp ^ 8'h80);
wire signed [7:0] clave_wave = $signed(clave_ramp ^ 8'h80);
wire signed [7:0] snare_wave = noise[0] ? 8'sd127 : -8'sd128;

wire signed [16:0] bass_product = $signed({{9{bass_wave[7]}}, bass_wave}) * $signed({8'd0, bass_env});
wire signed [16:0] conga_product = $signed({{9{conga_wave[7]}}, conga_wave}) * $signed({8'd0, conga_env});
wire signed [16:0] snare_product = $signed({{9{snare_wave[7]}}, snare_wave}) * $signed({8'd0, snare_env});
wire signed [16:0] clave_product = $signed({{9{clave_wave[7]}}, clave_wave}) * $signed({8'd0, clave_env});

wire signed [7:0] bass_sample  = bass_product >>> 10;
wire signed [7:0] conga_sample = conga_product >>> 10;
wire signed [7:0] snare_sample = snare_product >>> 10;
wire signed [7:0] clave_sample = clave_product >>> 10;

assign audio = $signed({bass_sample[7], bass_sample}) +
	$signed({conga_sample[7], conga_sample}) +
	$signed({snare_sample[7], snare_sample}) +
	$signed({clave_sample[7], clave_sample});

endmodule
