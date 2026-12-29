# Notes on the firmware of the C-DSP 8x12 DL (v2.11, main board)

Static analysis of `upgrade2.hex` (PIC32), December 2026. What has been checked on a real DSP is in `usb-protocol.md`; the rest has not. Licensing, activation and the inside of the Dirac engine are left out on purpose: the app does not touch them.

## In short
1. The main board firmware does no audio. It looks after USB, flash, the wired knob and IR. The sound is made by another chip, a SHARC.
2. The 896 items of the plugin cover the 1976 words of a preset. There are no unnamed stored parameters. A compressor per output exists in the map and the plugin hides it. Whether the SHARC runs it is not known.

## How it takes commands
- Frame: `[size][command][data...][checksum]`. Commands go from `00` to `49`; anything else is answered with `00`. 43 of them do something.
- Parameter writes (`13`, `30`) look at the first address byte: bit `0x40` = do not write to the SHARC, bit `0x20` = do not write to the flash, `80` = both.
- **There is no check of the address.** The bridge has to do it.

## Commands

| Cmd | What it does | Used by the app |
|---|---|---|
| 0x01, 0x02 | I2C write and read, a chip on the board | No |
| 0x03 | Restarts the DSP (answer `02 AA`) | No |
| 0x04 | Block write to an address | Yes, only to `FFC8`-`FFD7`, `FFE7`, `FF80`, `FF86` |
| 0x05 | **Block read** of an address. Also the name and date of the Dirac session of each preset, at `F000`, `F200`, `F400` and `F600` | Yes |
| 0x06, 0x07, 0x12 | Parts of Synchronize Config | No |
| 0x08 | **Reads the stored preset back**. The plugin never does | Yes |
| 0x0B | Slot operation | No |
| 0x11 | Replaces the program of the SHARC | **Never** |
| 0x13 | **Writes a parameter** (int or float) | Yes |
| 0x14 | Reads meters | Yes |
| 0x17 | Mute | Yes |
| 0x19 | Filter bypass | Yes |
| 0x1F | Sets a flag, no visible effect | No |
| 0x20 | Sends a message on the CAN bus of the board, probably for the wired knob | No |
| 0x24 | Rearranges the flash | **Never** |
| 0x25 | Changes preset (answer `02 AB`) | Yes |
| 0x26 | Reads the preset in use | No, it reads `FFD8` |
| 0x27 | Schedules a reload | No |
| 0x28 | Copies filters inside the DSP (from, to, 4 bytes per filter) | No |
| 0x30 | **Writes a biquad** | Yes |
| 0x31 | Hardware and DSP version | Yes |
| 0x34 | Digital input | Yes |
| 0x35, 0x37 | Learns an IR button; reads the learned ones | 0x35 |
| 0x38 | Place in the flash of an address, for the preset in use | Yes |
| 0x39 | Size and address of the Dirac filter of a channel. The first byte of the answer says 4, but there is data up to byte 9 | Yes |
| 0x3A, 0x3C | Write to the flash | No |
| 0x3B, 0x3E, 0x41 | Internal | No |
| 0x3D | Reads the flash, 24-bit address | Yes |
| 0x3F | Dirac on or off (waits 300 ms) | Yes |
| 0x42 | **Master and sub volume** | Yes |
| 0x43, 0x44, 0x45 | Test signal of the Dirac measurement: play, is it playing, stop (`03 45 1C`) | Only the stop, by the bridge, after Dirac mode |
| 0x46 | Reads 35 bytes, not identified | No |
| 0x49 | Not identified; erases and writes flash | **Never** |

Commands to stay away from: `11` and `24` (a half-done one leaves the DSP without a valid program), `3A` `3C` `06` `49` (write straight to the flash), `01` `02` `20` (other chips), `43` (plays a sweep in the speakers), `03` (restarts, cuts the sound).

## The hidden compressor
Output 1; add 104 for each of the others.

| Parameter | Address | Factory |
|---|---|---|
| Status | 713 | 3 = off, 2 = on |
| Threshold | 715 | -30 dB |
| Make-up gain | 716 | 0 dB |
| Ratio | 717 | 4:1 |
| Knee | 718 | 20 |
| Attack | 719 | 40 ms |
| Release | 720 | 100 ms |

To find out if it works: turn on the compressor of one output with a low threshold and look at its gain reduction meter (688 to 699, one per output).

Other meters: inputs 680 to 687, outputs 700 to 711, in and out of Dirac 1960 to 1967 and 1968 to 1975.

## An open USB link can hang the DSP
- With USB connected, the DSP sends notices nobody asked for when the volume, the mute, the source or the preset change, for example at the wired knob or the remote.
- Before and after each notice the firmware waits in a loop for the computer to read it. **There is no time limit and no watchdog.** If nobody reads, the microcontroller stops there: the knob, the remote and USB stop answering. The sound should go on, because the SHARC is another chip.
- The firmware only takes USB as disconnected when the bus is suspended.
- So the dangerous state is **connected with nobody reading**. Connected and always reading is what the official plugin does. Disconnected is safe too.

## The flash and its wear
- The firmware writes with opcodes `84` and `87` and pages of 512 bytes. Those are the two RAM buffers of an AT45 DataFlash: several writes to the same page cost one erase. The exact chip was not looked up on the board. The datasheets of that family give at least 100,000 erases per page.
- Reading does not wear it. So the app plays changes without saving (`A0`) and saves them together (`C0`) a few seconds later.

## What the app shows of Dirac Live
Read only. The Dirac page fills itself, per preset.
- **Filter:** read from the DSP. `03 39 [channel]` gives the number of FIR coefficients (bytes 2 and 3), their address (4 and 5), the number of biquads (6 and 7) and their address (8 and 9), high byte first. `04 38 [address]` gives the place in the flash (bytes 4 to 6), and `06 3D [place, 3 bytes] [n]` the data, float32, low byte first. **The FIR is kept first coefficient first, and the biquads carry on where it ends**: their outputs are added, and they hear the input 640 samples later. Measured at the outputs of a real DSP on 29 December 2026; and in every filter of Dirac Live the end of the FIR meets the start of the biquads. The delay of Dirac is therefore 384 samples, 8 ms. In a channel without correction the last FIR coefficient and the `b0` of each biquad are 1/31. (Until that day this page said last coefficient first and side by side, and the app drew the lows of the filter wrong.) The official helper on port 5333 cuts the answer to `39` at 4 bytes, so this does not work with `--helper`: it needs somebody who reads the whole 64 bytes, such as `dirac/usbhost` or the ESP32.
- **Session name and date:** `05 05 [address] [n]`, slots at `F000`, `F200`, `F400` and `F600` (seen on a real DSP). The first byte is the format: `00` or `FF` is an empty slot.
- **Measured:** not in the DSP. It is in the Dirac Live project of the computer (`~/Dirac/projects`). `dsp_lab.py` looks for the project by the name of the session, then by the date. Only the average of each channel is kept, 121 points.
- **Expected result:** measured plus filter, worked out in the app. It is not the prediction Dirac Live shows.
- In the simulated DSP the filter is made up, and the page says so.

## Dirac Live over the network
Works, tested on a real DSP on 26/12/2026: Dirac Live connects, measures and exports with the USB of the DSP carried over TCP (7 channels exported in about 2 s). Both ends were on the same Mac. Over Wi-Fi, to an ESP32, it is not tried yet.
- Dirac Live does not talk USB with the DSP. It looks for devices on the network. The C-DSP has no network, so a program that comes inside the plugin, `minidsp_dirac`, stands in between: it opens the DSP over USB and shows it to Dirac Live. That is why Dirac Live only finds the DSP when started from the plugin.
- That program only knows USB, so typing the address of the ESP32 in the plugin does not help Dirac Live.
- `dirac/usbnet.c` is loaded into a copy of that program and stands in for the USB port. It sends the 64-byte reports, whole and unchanged, over TCP to whoever has the DSP: `dirac/usbhost.c` on the same Mac, or later the ESP32. `dirac/dirac.sh` builds and runs it all.
- Dirac Live refuses the device if the manufacturer, product and version are not the ones in the USB descriptor of the DSP (`MiniDSP`, `C-DSP-8x12-DL`, 2).
- The link: the client connects to port 5334 and sends `CDSP-USB 1` and a line feed. The answer is `OK`, or `NO` and the reason, and a line feed. After that, only reports of 64 bytes, both ways. One client at a time.
- It takes the DSP for itself: while it runs, neither the plugin, nor the pages, nor the bridge can use it. "Measure with Dirac Live" in the app hands the DSP over and takes it back (`online-access.md`, Dirac mode).
- The computer has to be in the car anyway, for the microphone. A USB cable from the DSP to the computer still works, with the official plugin alone.
