# Active task: PAiA EK-2 drum card

- Objective: Add optional PAiA EK-2 drum support to the Supersound core, using the July 1978 VIP wiring and Pin-8 protocol.
- Last verified baseline: Commit `e5316ed` contains the interface investigation. `feature-adds` was three commits ahead of `origin/feature-adds` before this implementation began.
- Changes: Added `rtl/paia_ek2.sv`, connected VIP OUT 3 in `COSMAC-VIP.sv`, added an Off/PAiA OSD option, included the module in `files.qip`, and updated the Supersound README entry. The model responds to a rising bit-7 strike pulse and active-low bits 0-3. It synthesizes four approximate decaying voices; the output mixer is widened to 10 bits.
- Tests and observed results: No tests or builds run. `git diff --check` returned no errors for tracked changes; the new module was reviewed statically.
- Unresolved issues: Exact EK-2 analog behavior is not reproduced; there is no local source for its component-level sound circuits. Strike timing, Pin-8 behavior, audio level and synthesis quality remain unverified.
- Exact next step: Review the implementation, then run the focused Verilator workflow with the Pin-8 binary and confirm an OUT 3 drum sequence triggers each modeled voice without disturbing Supersound audio.

# VIP Super-Chip black screen

- Goal is to boot Emma 02's VIP Super-Chip interpreter with user-supplied firmware and display `.sc8` games on MiSTer.
- The baseline had `feature-adds` one commit ahead of `origin/feature-adds`. The uncommitted loader put `SC8` in the OSD label field and truncated its 2048-byte copy limit to zero. The stock video path displayed eight bytes per line.
- `COSMAC-VIP.sv`, `rtl/vip_core.sv`, and `rtl/vp570.sv` accept both F6 file subindexes and copy all of `boot3.rom` to `0000` after loading the game at `0800`. `rtl/cdp1861.sv` combines two adjacent DMA bursts into a 128-dot row, displays it twice, and retains the 1861 DMA and interrupt timing. `rtl/vp590.sv` follows the paired luma buffer slots. `README.md` documents pressing hex A at startup. `sim/tb.cpp` adds `-S` and `-g`.
- WSL Verilator used stock `boot0.rom`, local Emma VIP `boot3.rom`, and the 32K RAM model. Synthetic `.sc8` and `.ch8` loads produced the expected pixels in high and low resolution. C-Tetris and H. Piper rendered by frame 60. Blinky and Emma's `Loopz (fix int exit)` rendered by frame 180. Original Loopz checks for RPL flags after `F285` and exits through `00FD` on a fresh start. CHIP-8 IBM Logo and CHIP-8X Blockout rendered. VP-570 and VP-590 passed standalone lint.
- Top-level Verilator lint stopped at framework and Quartus dependencies. FPGA timing, 128-dot output through the MiSTer mixer, and VP-590 color alignment await hardware verification. `git diff --check` reports three pre-existing OSD whitespace lines.
- Build in the Quartus GUI and try C-Tetris with `boot3.rom`, 32K RAM, and Auto boards. Load it through **Load SUPER-CHIP** and press hex A on the interpreter menu. To reproduce in WSL, run `sh sim/build.sh` and `CEDIV=16 sim/obj_dir/tb software/boot0.rom -32k -S software/boot3.rom -g '<game.sc8>' -s 8:A -f 60 -o sim/schip.pgm`.
