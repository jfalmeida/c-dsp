# Tests

Scripts that drive the app in a browser (Playwright, Chromium) or the bench (`dsp_lab.py`) alone, against the fake DSP. No real DSP is touched.

## Running them

```
cd src && python3 make.py && cd ..     # writes index.html and tests/test.html, the page the tests open
python3 tests/t_hold.py                # always from the repository root
```

- **One at a time.** Almost all start a bench on port 8080, and many on 5333 too (the port of the official plugin). Close `dsp_lab.py` first.
- They need Python with Playwright and its Chromium. `dec.js` needs only Node.
- Some start by deleting `logs/`, and most put the fake DSP back to the factory state (`fake_state.json`). Pictures and logs go to `tests/out/`.
- There is no total at the end. A fault is a line with `DIFF`, a traceback, or a list of page errors that is not empty (`errors [...]`). The ones marked "read" below have no `DIFF`: they print what happened, to be read.

`examples.js` has the tunings the tests start from. They are put in `test.html` only; the app has none.

## Files that are not in the repository

| What | Who needs it |
|---|---|
| `factory.xml`, beside `dsp_lab.py`: the untouched configuration, saved by the official plugin | All the `t_` ones but `t_back.py` and `t_drop.py` |
| `tune.xml`, in the same place: any tuning saved by the official plugin | Nobody has to have it. `fn.py` and `dec.js` check more with it; without it `fn.py` opens `factory.xml` |
| `wrangler` (`npm i wrangler`), with its path in `WRANGLER` | `t_online.py`, `t_esp_online.py` |
| ESP-IDF 5.5, with its path in `IDF_PATH` | `t_esp.py`, `t_xtc.py`, `t_xtc_storm.py`, `t_esp_online.py` (only its cJSON; build with `make` in `esp32/host`), `t_emu.py` (build it as `esp32/host/emu.c` says) |
| The QEMU of Espressif, with its path in `QEMU` | `t_emu.py` |

## What each one checks

| Script | What |
|---|---|
| `dec.js` | Reading filters and presets back from their coefficients (read) |
| `fn.py` | The controls, big screen and phone, with a made-up DSP inside the page (read) |
| `tp.py` | Every control has a description, and how it shows and hides (`MISSING` lines are faults) |
| `t_back.py` | The back button, and the volume limit of the bridge |
| `t_backup.py` | `dsp_lab.py backup` |
| `t_copy.py` | The copies of the presets that the bridge keeps |
| `t_dirac.py` | The Dirac page: sessions, filters, measurements from a project |
| `t_drop.py` | Lists that stay open while the DSP is polled |
| `t_emu.py` | The real firmware of the ESP32 in the emulator: start, power cuts, updates and the return to the version before. About ten minutes |
| `t_esp.py` | The bridge of the ESP32, built for this computer, against the app: 400 random messages compared with `dsp_lab.py`, power cuts, a DSP that goes away, rubbish |
| `t_raw.py` | Carrying the USB of the Dirac program over TCP, with stand-ins at both ends |
| `t_raw_esp.py` | Dirac mode of the same bridge: the DSP given to a computer and taken back, with what can go wrong |
| `t_save.py` | What a save leaves in the DSP when a write gets no answer, the power goes or something else changes the preset, and who can change the password. Needs the same as `t_esp.py` |
| `t_esp_online.py` | The same bridge with the online access, server included |
| `t_fast.py` | How fast a second page follows a change (read) |
| `t_hold.py` | Saving with a delay (read) |
| `t_inf.py` | What a speaker shows of the input filters that feed it (read) |
| `t_lab.py` | The bench as the official plugin sees it, and `real` with a stand-in for the USB helper |
| `t_lis.py` | Solo and "listen without EQ" (read) |
| `t_meta.py` | Names, speaker types and pairings shared by the pages (read) |
| `t_many.py` | Many outputs of one type: each one is in the car and in the table, none on top of another |
| `t_meters.py` | The Meters page: the needles, the input of each dial, the scale, and that it fits |
| `t_mode.py` | Dirac mode, with a stand-in for the official program |
| `t_online.py` | Online access, server included |
| `t_preset.py` | Changing preset: what the DSP loads, and what plays |
| `t_pull.py` | Reading a preset another program changed. `ext.js` makes those changes |
| `t_race.py` | Three pages reading and changing preset at the same time (read) |
| `t_remote.py` | Changes made at the wired knob or the remote (read) |
| `t_review.py` | One check per fault found in the review of December 2026 |
| `t_role.py` | Speaker types (read) |
| `t_safe.py` | What must not happen: a loud jump of the volume, a write in the wrong preset, a refused save taken for good, commands that could damage the DSP, a name that runs as code |
| `t_slow.py` | Three pages on a DSP as slow as the real one |
| `t_sub.py` | The subwoofers in the drawing of the car (read) |
| `t_two.py` | Two pages changing things at the same time (`DIFFERENT` lines are faults) |
| `t_update.py` | The update of the ESP32 from the page: the bar, the restart, a wrong password or file. With a stand-in for the device |
| `t_xtc.py` | Crosstalk cancelling: the two sets of filters kept by the two bridges, the XTC key, the power cut at any moment, the knob half way, a DSP that refuses, Dirac off. Needs the same as `t_esp.py` |
| `t_xtc_storm.py` | The same with everything going wrong at random and two pages: answers that get lost, the knob, the power, the remote. After each round all must be whole again. `t_xtc_storm.py esp 100 12`: one bridge, from round 100, 12 rounds; a round that failed can be repeated by its number |
| `t_usb.py` | The USB link follows the pages, and saves before it closes |
