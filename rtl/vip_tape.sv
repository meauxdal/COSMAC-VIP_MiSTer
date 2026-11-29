module vip_tape
(
	input         clk,
	input         tick_us,
	input         stop,
	input         play,
	input         download,
	input         wr,
	input   [7:0] data,
	output        download_wait,
	output reg    loaded = 0,
	output reg    playing = 0,
	output reg    error = 0,
	output reg    ef2_n = 1,

	input         mem_busy,
	input  [63:0] mem_dout,
	input         mem_ready,
	output [19:0] mem_addr,
	output [63:0] mem_din,
	output  [7:0] mem_be,
	output        mem_wr,
	output        mem_rd
);

// VIP1, then a little-endian interval count and that many 32-bit words.
// Bit 31 is the EF2 pin level. Bits 30:0 are microseconds (nonzero).
localparam MAGIC = 32'h31504956;
localparam [31:0] MAX_INTERVALS = 32'd2097152;

reg download_d = 0;
reg [31:0] count = 0;
reg [31:0] written = 0;
reg [2:0] header = 0;
reg header_done = 0;
reg [1:0] byte_index = 0;
reg [23:0] partial;
wire [31:0] assembled = {data, partial};

reg write_pending = 0;
reg [20:0] write_index;
reg [31:0] write_word;

reg play_d = 0;
reg [31:0] next_index = 0;
reg [30:0] remaining = 0;
reg read_request = 0;
reg read_pending = 0;
reg word_valid = 0;
reg [63:0] read_word;
wire [31:0] interval = next_index[0] ? read_word[63:32] : read_word[31:0];

assign download_wait = write_pending || (download && (read_request || read_pending));
assign mem_wr = write_pending;
assign mem_rd = read_request;
assign mem_addr = mem_wr ? write_index[20:1] : next_index[20:1];
assign mem_din = {write_word, write_word};
assign mem_be = !mem_wr ? 8'hFF : write_index[0] ? 8'hF0 : 8'h0F;

always @(posedge clk) begin
	download_d <= download;
	play_d <= play;
	if (mem_wr && !mem_busy) write_pending <= 0;
	if (playing && !stop && !download && !write_pending &&
	    !read_pending && !word_valid && next_index < count) read_request <= 1;
	if (mem_rd && !mem_busy) begin
		read_request <= 0;
		read_pending <= 1;
	end
	if (mem_ready && read_pending) begin
		read_pending <= 0;
		word_valid <= playing && !stop && !download;
		read_word <= mem_dout;
	end

	if (download && !download_d) begin
		loaded <= 0;
		error <= 0;
		written <= 0;
		header <= 0;
		header_done <= 0;
		byte_index <= 0;
	end
	if (download && wr && !error) begin
		partial <= {data, partial[23:8]};
		byte_index <= byte_index + 1'd1;
		if (!header_done) begin
			header <= header + 1'd1;
			if (header == 3 && assembled != MAGIC) error <= 1;
			if (header == 7) begin
				header_done <= 1;
				count <= assembled;
				if (assembled == 0 || assembled > MAX_INTERVALS) error <= 1;
			end
		end else if (byte_index == 3) begin
			if (written >= count || assembled[30:0] == 0) error <= 1;
			else begin
				write_pending <= 1;
				write_index <= written[20:0];
				write_word <= assembled;
				written <= written + 1'd1;
			end
		end
	end
	if (!download && download_d) begin
		loaded <= !error && header_done && byte_index == 0 && written == count;
		error <= error || !header_done || byte_index != 0 || written != count;
	end

	if (stop || download) begin
		playing <= 0;
		ef2_n <= 1;
		word_valid <= 0;
	end else if (play && !play_d && loaded && !playing && !read_request && !read_pending) begin
		playing <= 1;
		error <= 0;
		next_index <= 0;
		remaining <= 0;
	end else if (playing && tick_us) begin
		if (remaining > 1) remaining <= remaining - 1'd1;
		else if (word_valid) begin
			ef2_n <= interval[31];
			remaining <= interval[30:0];
			next_index <= next_index + 1'd1;
			if (next_index[0] || next_index + 1'd1 == count) word_valid <= 0;
		end else if (remaining != 0) begin
			playing <= 0;
			ef2_n <= 1;
			error <= next_index != count;
		end
	end
end

endmodule
