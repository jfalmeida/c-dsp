# c-dsp

A web app to control a miniDSP C-DSP 8x12 DL from a browser, made for a car touchscreen and a phone. It does what the official plugin does for day-to-day tuning (levels, delays, crossovers, EQ, routing, presets, volume) and reads the tuning back from the DSP, so there is no "synchronize" step.

This is a personal project. It is not made or supported by miniDSP.

## Status

December 2026:

- The app works against a simulated DSP (`dsp_lab.py`), with several pages open at once.
- **Nothing has been tested on a real C-DSP yet.** The protocol comes from reading the official plugin (v1.14) and the firmware (2.11).
- The ESP32 firmware that will sit between the browser and the USB port of the DSP is not written.

## What is here

| Path | What it is |
|---|---|
| `index.html` | The app, one self-contained file. This is what the ESP32 will serve. |
| `dsp_lab.py` | Test bench for a computer: a fake DSP, or a bridge to the real one over USB. Python 3.8 or newer, no packages. |
| `src/` | Source of the app and `make.py`, which builds `index.html`. |
| `tests/` | The scripts used to check the app against the fake DSP. |
| `docs/protocolo-usb.md` | Protocol notes (in Portuguese): USB frames, addresses, reading a preset back, what the ESP32 must do. |
| `docs/analise-firmware.md` | What the main board firmware does, command by command (in Portuguese). |

## Try it

```
python3 dsp_lab.py          # fake DSP, opens http://localhost:8080
python3 dsp_lab.py --lan    # same, and other devices on the network can open it
python3 dsp_lab.py real     # real DSP over USB, read only (macOS, official plugin installed and closed)
python3 dsp_lab.py real --write
```

`real` uses the USB helper that ships inside the official plugin. With `--write`, the volume the app can ask for is capped (`--cap`, default -10 dB). Make the first writes with the amplifiers off.

The fake DSP starts from `factory.xml`, if that file is beside `dsp_lab.py`: a configuration saved by the official plugin with nothing changed. The file is not in this repository. Without it the fake DSP starts empty, and the app shows `Go live` instead of reading a preset.

## How the app talks to the DSP

- One USB HID frame per binary WebSocket message, to `ws://<host>/ws`.
- On connect and on each preset change, the app reads the stored preset from the DSP and rebuilds frequencies, Q and gains from the filter coefficients.
- A change is heard at once and saved to the DSP memory after a few seconds without changes (Setup, Saving).
- The bridge passes each write on to the other pages, so every open page follows.
- Names, speaker types and pairings are not in the DSP. The bridge keeps them as notes and gives them to each page that connects.

- Setup shows the Dirac Live session saved in each preset (name, date), read from the DSP and never written.
- The app can open a Dirac Live project (`.liveproject`) and draw what the microphone measured behind the filters of each speaker. The file is read in the browser. Only the averages are kept, and the open pages share them.

- It also reads back the correction filters Dirac Live left in the DSP and draws them with the measurement. Read only. This needs the ESP32: the official helper used by `dsp_lab.py real` cuts the answer it depends on.
- The bench opens the USB link with the first page and closes it 10 seconds after the last one (`--idle`), saving first what was still to be saved. The ESP32 has to do the same: the DSP firmware can hang if the link is up and nobody reads it.

The details are in `docs/protocolo-usb.md`.

## Build

```
cd src
python3 make.py
```

This writes `index.html` and `tests/test.html`.

## Tests

Build first, because `tests/test.html` comes from the build. Then run them from the repository root, for example `python3 tests/t_hold.py` or `node tests/dec.js`. They need Python with Playwright (Chromium) and Node. The bench tests need `factory.xml`, and `dec.js` and `fn.py` also need `tune.xml` (any tuning saved by the official plugin), both beside `dsp_lab.py`.

## Fonts

The app embeds Barlow and Barlow Semi Condensed, under the SIL Open Font License (`src/fonts/OFL.txt`).
