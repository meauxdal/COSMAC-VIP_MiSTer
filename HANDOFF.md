# Active task: PAiA EK-2 drum card

- Objective: Implement and verify optional PAiA EK-2 drum support for the Supersound core, using the July 1978 VIP wiring and Pin-8 protocol.
- Last verified baseline: Commit `e5316ed` contains the interface investigation. `feature-adds` was three commits ahead of `origin/feature-adds` before this implementation began.
- Changes: Added `rtl/paia_ek2.sv`, connected VIP OUT 3 in `COSMAC-VIP.sv`, added an Off/PAiA OSD option, included the module in `files.qip`, and updated the Supersound README entry. The model responds to a rising bit-7 strike pulse and active-low bits 0-3. It synthesizes four approximate decaying voices; the output mixer is widened to 10 bits.
- Tests and observed results: No tests or builds run. `git diff --check` returned no errors for tracked changes; the new module was reviewed statically. User reports Pin-8 works fine; drum-card model behavior remains unverified.
- Unresolved issues: Exact EK-2 analog behavior is not reproduced; there is no local source for its component-level sound circuits. Drum triggers and audio mix remain unverified.
- Exact next step: Run the focused Verilator workflow with a Pin-8 binary and confirm an OUT 3 drum sequence triggers each modeled voice without disturbing Supersound audio.

# VIP Super-CHIP

- Goal is to boot Emma 02's VIP Super-CHIP interpreter with user-supplied firmware and display `.sc8` games on MiSTer.
- The baseline had `feature-adds` one commit ahead of `origin/feature-adds`. The uncommitted loader put `SC8` in the OSD label field and truncated its 2048-byte copy limit to zero. The stock video path displayed eight bytes per line.
- `COSMAC-VIP.sv`, `rtl/vip_core.sv`, and `rtl/vp570.sv` accept both F6 file subindexes and copy all of `boot3.rom` to `0000` after loading the game at `0800`. `rtl/cdp1861.sv` combines two adjacent DMA bursts into a 128-dot row, displays it twice, and retains the 1861 DMA and interrupt timing. `rtl/vp590.sv` follows the paired luma buffer slots. `README.md` documents pressing hex A at startup. `sim/tb.cpp` adds `-S` and `-g`.
- WSL Verilator used stock `boot0.rom`, local Emma VIP `boot3.rom`, and the 32K RAM model. Synthetic `.sc8` and `.ch8` loads produced the expected pixels in high and low resolution. C-Tetris and H. Piper rendered by frame 60. Blinky and Emma's `Loopz (fix int exit)` rendered by frame 180. Original Loopz checks for RPL flags after `F285` and exits through `00FD` on a fresh start. CHIP-8 IBM Logo and CHIP-8X Blockout rendered. VP-570 and VP-590 passed standalone lint.
- Top-level Verilator lint stopped at framework and Quartus dependencies. The user reports Super-CHIP is integrated but unverified; hardware behavior remains to be checked.
- Exact next step: Verify Super-CHIP on hardware with `boot3.rom`, 32K RAM, and a `.sc8` game.

# Current roadmap

- Printer is a candidate for the next hardware feature; investigate VideoBrain as a reference before choosing an interface or implementation.
- Virtual tape is important. Use WAV audio files and TAP files as binary conversions of the audio data; investigate existing VIP monitor/tape behavior before choosing the data path.
- VP-601/611 ASCII keyboard support is done. 32K RAM is already available.
- J-VIP serial monitor is done: the VIP is the host and the terminal is the remote device. UART supports operations including loading software; it is not intended to connect the VIP online.
- Fullset is in good shape; continue looking for additional hybrid titles.
- PAiA drum support is implemented; verify it with Pin-8. Four-voice Supersound works on hardware, and Pin-8 works fine.
