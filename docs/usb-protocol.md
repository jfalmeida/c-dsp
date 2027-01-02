# USB protocol of the C-DSP 8x12 DL

From static analysis of the official package v1.14 (Mac plugin and firmware 2.11), December 2026. Tested on a real DSP (firmware 2.11) on 26/12/2026: reading the presets, writing gains, delays, routing, filters and bypass with `80` (read back equal) and changing preset. Dirac Live measuring and exporting was tested there too (`firmware-notes.md`). Not tested there yet: `A0` and `C0`, volume, mute, Dirac on and off.

**Time per question:** about 28 ms through the helper of the official plugin, about 2 ms over USB without it. `dsp_lab.py real` uses the second, and the first with `--helper`. The times below are with the helper.

## USB (descriptor in firmware 2.11)
- VID `0x2752`, PID `0x0047`. Harmony DSP 8x12: PID `0x0048`.
- Vendor-specific HID, 64-byte reports, no report ID. Interrupt endpoints `0x81` (IN) and `0x01` (OUT), interval 1 ms.
- `bMaxPacketSize0 = 8`: not High Speed, so in principle fine for the USB host of an ESP32-S3 (Full Speed).
- The plugin accepts hardware ID 11 or 25 and DSP version 97, 98 or 255. The DL ships with version **98**. minidsp-rs only knows 11/97.

## Frame
`[size] [command] [data...] [checksum]`
- Size = bytes including itself, without the checksum. Checksum = sum of the bytes before it & 0xFF.

| Function | Bytes (without checksum) | Source |
|---|---|---|
| Master volume | `03 42 vv`, vv = -2 x dB (0 = 0 dB, 40 = -20 dB) | plugin |
| Master volume + sub | `04 42 vv ss`, ss = (12 - dB) x 2. **0 dB = 24, and 0 = +12 dB.** Sub from -72 to +12 dB | plugin |
| Mute | `03 17 00/01` | plugin |
| Preset | `04 25 pp rr`, pp = 0 to 3, rr = reset | plugin |
| Digital input | `03 34 ss`, 0 = TOSLINK, 1 = SPDIF according to minidsp-rs | plugin + minidsp-rs |
| Dirac on/off | `03 3F xx`: 0 or 1 sets it, 2 or more toggles | plugin + firmware |
| Read volume and mute | `05 05 FF DA 02` | plugin |
| Read preset, source, volume, mute | `05 05 FF D8 04` | minidsp-rs |
| Read sub volume | `05 05 FF E9 01`, dB = 12 - value/2 | plugin |
| Sub channels and knob mode | address `FFE7`, 2 bytes LE: bits 0 to 11 = outputs 1 to 12, bit 15 = knob controls the sub. Write `06 04 FF E7 lo hi` | plugin |
| REM out delay | `FF80`, uint16 LE = (seconds - 1) x 10, at least 4 s | plugin |
| Power off delay | `FF86`, uint16 LE = seconds x 10 | plugin |
| Learn IR | `04 35 nn 01`: 1 mute, 2 vol+, 3 vol-, 4 and 5 sources, 7 to 10 presets, 12 Dirac | plugin |

### Writing parameters
3-byte address: `80 hi lo`. Values in little-endian.
- Integer (status, delay in samples at 48 kHz, polarity): `09 13 80 hi lo` + int32.
- Real (gains in dB, compressor): `09 13 80 hi lo` + float32.
- Biquad: `1B 30 80 hi lo 00 00` + 5 float32 (b0, b1, b2, -a1, -a2). The 4 biquads of a crossover are 5 addresses apart.
- Filter bypass: `05 19 80 hi lo` off, `05 19 00 hi lo` on.
- Compressor: status 2 on, 3 off. The plugin has a hidden panel that writes threshold (-90 to 0 dB), ratio (1 to 50), attack (15 to 100 ms) and release (15 to 1000 ms). Whether the DSP runs it is not known.
- Longest delay 20 ms.
- Read meters: `05 14 hi lo n`, answered with n float32.
- The Bessel 12 of the plugin uses alpha = sin(w x sqrt(3)/2). The app does the same, to get the same coefficients.

## Addresses
**Not the ones of the "C-DSP 8x12 v2" in minidsp-rs: 0 of 252 names in common have the same address.**

For output n (1 to 12), add 104 x (n-1):

| Parameter | Output 1 |
|---|---|
| Mute (status: 2 = on, 1 = muted) | 712 |
| Gain | 714 |
| Delay | 721 |
| Polarity | 725 |
| PEQ_n_1 to PEQ_n_10 | 726 to 771 (step 5). **Reverse order on screen: EQ1 of the plugin = PEQ_n_10** |
| Crossover (2 blocks) | 776 and 796 |

Meters: inputs 680 to 687, outputs 700 to 711. Output mixer: gains 488 to 583. Confirmed against an .xml saved by the plugin.

`BM_DGain` is how much of each input goes to the bass management sum, not a mute of the input. The plugin links pairs separately: EQ, crossover, input high-pass and input low-pass.

Factory configuration: the 12 outputs open at 0 dB, no crossover, EQ or delay. **With tweeters on active outputs that is full range to a tweeter.**

## The plugin never talks USB itself
- On start it launches a helper: `Contents/Resources/add/MiniDSP_47/MiniDSP.app/Contents/MacOS/MiniDsp` for USB product `0047` (`MiniDSP_48` for `0048`; `add/MiniDSP.app` looks for another device). The helper listens on TCP 5333 and passes frames to and from the USB.
- The helper opens the port (on 127.0.0.1) only once it sees the DSP, takes one connection at a time and treats each TCP read as one 64-byte report: **one frame per send**. It quits when the client hangs up.
- Over TCP the replies have **no checksum**: the first byte is the size including itself; `00`, `01` and `FF` are one-byte replies (`01` = ok).
- The manual says the IP field of the plugin is "Reserved for future use", but the plugin 1.14 has the code: it connects to port 5333 of the address typed there. With nothing typed it uses 127.0.0.1.
- Start of the plugin: `05 FFA1 x1` (DSP version, 98), `31 01` (answer `05 31 major minor hwid`, hwid 11), `05 FFC8 x16` (4 time stamps, big-endian), source, `FFD8`, `FFFE` (board id), `FFE5`, `FFE0`, `FFDA`. If the stamp of the preset is the one in the local file, it takes it as synchronized.
- Writing a stamp: `08 04 FF (C8 + 4 x slot)` + 4 bytes big-endian. The plugin makes a new one on the first change after connecting.
- Answer to a preset change with reset: `02 AB`. To the restart command (`02 03`): `02 AA`.
- **Synchronize Config**: `25 pp 00`; `09 12 04 87 07 13 0F 00 00` (header); blocks `3F 12` + 61 bytes, with the 1976 values of the preset in order of address, 4 bytes little-endian each; `03 07 01`; `06 06 02 05 01 E3` and blocks `06 82` with the bypassed filters, 3 bytes each; `03 07 02`. Answers: `07 01` gets `01`; `07 02` gets `02 02`, which lets it go on; then it reads `FFA3` (has to be a low value, 0 will do), writes the stamp and sends `25 pp 01`, answered with `02 AB`. Without the `02 02` in the right place the plugin never sends anything again.
- The same tuning sent by the plugin and by the app: 1892 of 1892 values equal byte by byte, and the 160 bypassed filters too (`python3 dsp_lab.py compare`).
- **The plugin does not read the tuning from the DSP.** What is changed in the app does not show in the plugin; it goes over as an .xml.

## Reading the preset back
The manual says it cannot be done and the plugin does not do it, but the firmware has the command:
- **`08 [section] [n]`**: reads `n` bytes (**58 at most**: the DSP writes a report counter in the 64th byte, over the 59th byte of data; seen on a real one, 26/12/2026) of a section kept in flash for the preset in use. Bit 7 of the section at 0 starts from the beginning, at 1 goes on. Answer: `[n+5] 08 [flash address, 3 bytes] [data]`.
- **Section 1**: a 7-byte header, then the 1976 values in order of address, 4 bytes each (place = 7 + 4 x address).
- **Section 2**: `05 [size, 2 bytes]` and one 3-byte entry per filter: `[number of biquads | 0x80 if bypassed] [address hi lo]`.
- **Two memories, chosen in the first address byte of `13` and `30`**: `80` writes to the DSP and to the flash; **`A0` (bit 0x20) only to the DSP, playing and not saved; `C0` (bit 0x40) only to the flash, without touching what plays.** The bypass (`19`) has no such choice: it always writes to both.
- The app reads both sections on connecting and on each preset change (146 frames, about 4 s) and works out frequency, Q, gain and type from the coefficients. Names are not in the DSP. An EQ band at 0 dB is stored as "no filter", without a frequency (the app keeps it in the notes).
- **The bridge keeps a copy of each preset it read** and answers the next `08` itself, so only the first reading of a preset takes that long. When a reading starts it asks the DSP for the preset in use and the 4 stamps (2 questions); the copy counts only if the stamp is the same. Every write that goes to the flash through the bridge goes into the copy too; a write without an answer, a write of the official plugin, or a frame not understood throws the copies away. The ESP32 can do the same: 8.4 kB per preset. With the real DSP the copies are also kept in `copies.json` (the ESP32: in its own flash), so each preset is read only once. A preset leaves that file before anything is saved in it and comes back with the new stamp.
- Command `08` has a single reading position in the DSP. Two pages reading at the same time trip over each other. The app notices by the flash address in each answer and starts again after a random wait.
- The app never offers to send the local preset by itself: the DSP is the truth. If it cannot read it, it shows `Go live` and keeps trying.

## Several pages on one DSP: what the bridge has to do
- **Each write from one client goes to the other clients with `FE` in front** (replies of the DSP never start with `FE`). The app applies it to its image of the DSP, without reading again.
- **Notes between pages:** a message that starts with `FD` never goes to the DSP. The bridge keeps the last of each kind (field `k` of the JSON that follows), sends it to **all** clients, the sender too, so that everyone sees them in the same order, and hands the ones it has to whoever connects. The ESP32 should keep them in non-volatile memory; if it loses them, the pages send them again.
  - `lis`: preset, outputs on solo, outputs without EQ.
  - `set`: shared settings: `hold`, `nap`, `cap`, `guard` and `t` (see `online-access.md`).
  - `m0` to `m3`, one per preset: name of the preset; per input, name and pairing; per output, name, speaker type, distance, pairing, and frequency and Q of the EQ bands at 0 dB. Carries the time of the edit; the newest wins.
  - `d0` to `d3`, one per preset: the average of the Dirac Live measurements per channel, and the session it belongs to. About 4.5 kB each, so the bridge has to take WebSocket messages of that size. The newest wins.
  - `sav`: frames that would save the changes of this page. `f` = what plays and is not in the flash yet (`C0`); `u` = what takes out a solo or "no EQ" (`A0`); `p` = preset. **This note is not kept nor passed on.** The bridge keeps the frames by address and forgets each one when that address is saved, when the preset changes and when it loses the DSP.

## USB only while it is used (rules for the ESP32; done and tested in `dsp_lab.py` with the simulated DSP)
The firmware gives a good reason: see "An open USB link can hang the DSP" in `firmware-notes.md`.
1. **Connect with the first page.** Always accept the WebSocket and say whether the DSP is there (`FB {"dsp":…}`). What a page asks before that is thrown away. The next pages use the same link.
2. **While it is up, always read.** Always have a read pending on endpoint `0x81`, even with nothing asked. Never stay connected without reading.
3. **Drop who does not answer.** A phone that walks away does not say goodbye. Ping every 5 s, out after 15 s of silence.
4. **Wait 10 s after the last page**, so that reloading a page does not disconnect anything.
5. **Finish the work before disconnecting:** read the preset in use; if it is the one of the frames still to be saved, send the `u` ones, then the `f` ones, and if there were any `f` write a new stamp. If it is another preset, throw them away. Delete the `lis` note.
   - The `f` ones are also saved **before anyone starts reading the preset** (`08 01`) and when a page arrives. So the flash is always what plays, minus solo and "no EQ".
6. **Really disconnect:** cut the USB port (`usb_host_lib_set_root_port_power(false)` in ESP-IDF), so that the DSP sees the bus suspended. To stop reading and leave the port alive is the worst case.
7. **Match each answer to its question.** One question at a time. The DSP also speaks without being asked (knob, remote) and can be late. A read repeats the command and the address; a write only gets `00`, `01`, `FF` or `02 xx`. Time limits: read 0.5 s, write 1 s, preset 2.5 s, Dirac 1.5 s (chosen for the 28 ms of the helper). After one is missed, ask `05 FFA1` before going on, to throw away what may still come.
8. Hand the pages the whole 64-byte reports: the answer to `39` has data beyond the size it announces, and the helper of the official plugin cuts it there.

Disconnecting in software does not separate the grounds. If alternator noise shows up, feed the ESP32 from the same point as the DSP or add a USB isolator (Full Speed).

## Crosstalk cancelling: two sets of filters in the bridge (tested with the simulated DSP only)
A preset can have two sets of Dirac filters, without the cancelling and with it. Two channels, one for each side (say 1 and 2), have other filters in each set. Two more, the crossed ones (say 4 and 5), play each side through the speakers of the other: their filters stay in the DSP, and only their inputs in the routing open and close. The DSP has one set, in the flash and playing. The bridge keeps both, and the XTC key of the Meters page changes from one to the other. Which channels they are comes with the filters: nothing here assumes it.

Messages, with `FA` in front:
- `FA 02 [preset]` + the two sets, from a program on the local network: the bridge keeps them if they make sense, and answers `FA {"kept": true|false, "p": preset}`. With nothing after the preset, it forgets them. Not accepted from a page on the internet.
- `FA 01 [preset] [0|1]`, from a page: change to the set without it (0) or with it (1).
- `FA {"p", "on", "t", "d"}`, to the pages: what the preset in use has. Without `on` it has no crosstalk cancelling, and the app shows no key. `t` tells one pair from another, `d` are the two channels of the sides and the two crossed ones, `why` says why nothing was done.

The two sets, in bytes: `01`, the two channels of the sides, the two crossed ones (from 0), 4 bytes that tell this pair from others, and then runs of values: address (2 bytes), how many (2 bytes), the values without it, the values with it (4 bytes each, as in the DSP). Only the gain, the delay, the FIR and the biquads of the channels of the sides, and the routing of the crossed ones. The biquads first, the routing last.

What the bridge does:
1. **It looks before it believes.** When the DSP is found, when the preset changes and after somebody writes other Dirac filters, it reads those values from the flash and compares. If they are not one of the two sets, there is no key. So filters exported later by Dirac Live are never written over.
2. **The change:** mute; write the values with `A0` (playing only), closing the crossed channels first and opening them last; wait until 200 ms after the last biquad; sound back; write the same with `40` (flash only), a new stamp, and the routing to the other pages with `FE`. If it was muted before, it stays muted. 162 writes: about 0.55 s muted, calculated from the 0.7 s that four filters took on the real DSP.
   **The biquads** get zeros first, all of them, and then the new values, always two whole ones in a write (10 values, not 14). One that is half old and half new for 3 ms can be unstable, and what the old ones had inside makes the new ones ring. Calculated in 12 invented cars, 200 ms after the last biquad, the worst one: 27 dB above the music with 14 values in each write, 10 dB below with whole biquads, 56 dB below with the zeros too.
3. **The knob can change the preset at any moment.** So the bridge asks which one is in use before each write to the flash, and about every 40 ms while it only changes what plays. If the last write got to another preset before that was seen, it puts back what was there: the DSP had loaded it before, so it is what plays. That does not work for the switches that open and close the inputs (below address 88), which the DSP always reads back as 1: then it only says so.
4. **If the power goes half way:** before starting, it keeps which set was asked for and the stamp of the preset. The next time it sees that preset with that stamp, it writes the whole set again. It also keeps that it was the one that muted, whichever preset is in use when it comes back: the sound returns when what plays was looked at and is whole, also with no page open (the board only). If the DSP does not take the sound back, it asks again every second. Muting by hand meanwhile wins.
5. **If the DSP refuses a write,** it loads the preset again from the flash and says so.
6. **With Dirac off** the channels let everything through, and the crossed ones would play each side in the speakers of the other. So the bridge closes them, playing only, before it turns Dirac off or when it sees that the remote did, and opens them after. The key is grey.

To try on the bench, with the amplifiers off: that the change makes no click, how long it is, and item 6.

## Saving with a delay (not proven on the real DSP)
- Each change goes to the DSP at once with `A0` (playing only). After `hold` seconds without changes (10 by default, Setup, Saving, 0 to 600) the app saves what differs from the flash with `C0` and writes the stamp. With `hold` = 0 it uses `80`, like the plugin.
- It also saves when the page is closed or hidden, before pausing and before changing preset. If the page that made the change loses its link, the bridge saves for it.
- Solo and "listen without EQ" are only `A0`: they never reach the flash.
- Until it is saved, a change is lost if the DSP loses power or if the preset is changed at the knob or the remote (the app says so). More than 40 different values at once (opening an .xml, copying a preset) are saved right away.
- **First test on the bench:** change a gain, hear it, cut the power before the 10 s and see that the old value is back; do it again, wait for `Live`, and see that it stayed. If `A0` or `C0` do not behave like that, set `hold` to 0.

## Safety
- First writes with the amplifiers off.
- Limit the volume in the firmware of the ESP32. Careful: `vv = 0` is full volume.
