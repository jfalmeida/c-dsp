# c-dsp

A web app to control a miniDSP C-DSP 8x12 DL from a browser, made for a car touchscreen and a phone. It does what the official plugin does for day-to-day tuning (levels, delays, crossovers, EQ, routing, presets, volume) and reads the tuning back from the DSP, so there is no "synchronize" step.

This is a personal project. It is not made or supported by miniDSP.

## Status

December 2026:

- The app works against a simulated DSP (`dsp_lab.py`), with several pages open at once.
- On a real C-DSP (firmware 2.11, on the bench, through a Mac) it reads the presets, changes preset and writes a whole tuning, which reads back equal. Playing without saving, volume, mute and Dirac on/off are still to be tested there. The protocol comes from reading the official plugin (v1.14) and the firmware.
- Dirac Live works on that DSP through `dirac/`, with the USB carried over TCP: it connects, measures and exports (7 channels in about 2 s). So does the button in the app. The TCP link has only been used inside one Mac so far, not over Wi-Fi.
- Online access, for a car whose browser refuses local addresses, works on Cloudflare with the simulated DSP. It has not been tried in the car yet.
- The firmware of the ESP32 that will sit between the browser and the USB port of the DSP is written (`esp32/`). It passes its tests on a computer and in the emulator, and has not run on a real board yet.

## What is here

| Path | What it is |
|---|---|
| `index.html` | The app, one self-contained file. This is what the ESP32 serves. |
| `dsp_lab.py` | Test bench for a computer: a fake DSP, or a bridge to the real one over USB. Python 3.8 or newer, no packages. |
| `src/` | Source of the app and `make.py`, which builds `index.html`. |
| `server/`, `wrangler.jsonc` | The server for online access: a Cloudflare Worker that joins the pages and the car. |
| `dirac/` | Dirac Live without the DSP on its own USB port: carries the USB of the official Dirac program over TCP. For a Mac. |
| `esp32/` | The firmware of the ESP32-S3: how to build it, install it and set it up. |
| `tests/` | The scripts used to check the app against the fake DSP. How to run them is in `tests/README.md`. |
| `docs/usb-protocol.md` | Protocol notes: USB frames, addresses, reading a preset back, what the ESP32 must do. |
| `docs/esp32-board.pdf` | The board for the car, hole by hole: parts, wires, and a page to print at real size. |
| `docs/online-access.md` | Online access: how it works, how to set it up, the messages, what is safe. |
| `docs/firmware-notes.md` | What the main board firmware does, command by command, the filters Dirac Live leaves in the DSP, and how Dirac Live reaches it over the network. |

## Try it

```
python3 dsp_lab.py          # fake DSP, opens http://localhost:8080
python3 dsp_lab.py --lan    # same, and other devices on the network can open it
python3 dsp_lab.py real     # real DSP over USB, read only (macOS, official plugin installed and closed)
python3 dsp_lab.py backup   # copies the four presets of the real DSP to backup/ (not the Dirac filters)
python3 dsp_lab.py real --write
```

`real` talks to the DSP through `dirac/usbhost`, which it builds the first time (it needs Apple's command line tools: `xcode-select --install`). `--helper` goes through the helper that ships inside the official plugin instead: slower, and without the Dirac filters. With `--write`, the bridge holds the volume to the limit set in the app (Setup, Limits; -10 dB until somebody changes it), and `--cap` can make it lower. Make the first writes with the amplifiers off.

The fake DSP starts from `factory.xml`, if that file is beside `dsp_lab.py`: a configuration saved by the official plugin with nothing changed. The file is not in this repository. Without it the fake DSP starts empty, and the app shows `Go live` instead of reading a preset.

## The board for the car

Where each part and each wire goes, on a 71 x 94 mm perfboard (30 x 25 holes): a 12 V converter for the DSP, an isolated 5 V converter for the ESP32-S3, and a USB-C socket for the cable to the DSP. **This is a plan: it has not been built or measured yet.** To print it at real size: [docs/esp32-board.pdf](docs/esp32-board.pdf).

![The parts, seen from above](docs/esp32-board-parts.png)

![The wires, seen from below](docs/esp32-board-wires.png)

- The DSP only sees a USB cable that carries 5 V, and the USB port of these ESP32 boards does not give them. So the DSP hangs from its own socket: GPIO19 is D-, GPIO20 is D+, and the 5 V come from the converter through a resettable fuse. Never 5 V on a GPIO.
- The ground of the car and the ground of the 5 V are never joined on the board.
- That socket always has 5 V. Only the DSP goes there, never a computer or a charger.

## How the app talks to the DSP

- USB HID frames over a WebSocket at `/ws`, many in one message, answered in one message. Each message says which preset it is for, and the bridge does not write to another one.
- On connect and on each preset change, the app reads the stored preset from the DSP and rebuilds frequencies, Q and gains from the filter coefficients.
- A change is heard at once and saved to the DSP memory after a few seconds without changes (Setup, Saving).
- The bridge passes each write on to the other pages, so every open page follows.
- Names, speaker types and pairings are not in the DSP. The bridge keeps them as notes and gives them to each page that connects.
- "Measure with Dirac Live", on the Dirac page, gives the DSP to the official Dirac programs on the Mac (`dirac/`) and takes it back when they end. It needs the official plugin, Dirac Live, a valid licence and the command line tools of Apple. Nothing of the licence or of Dirac is changed.
- The Dirac page shows, for the preset in use, what the microphone measured, the filter Dirac Live left in the DSP and the expected result (the two added). It fills itself. With the filter come the gain and the delay the calibration gave to each channel.
- The measurement is not in the DSP. The bench looks for it in the Dirac Live projects of the computer (`--dirac`, default `~/Dirac/projects`, read only), or a `.liveproject` is opened by hand. Only the averages are kept, and the open pages share them.
- The bench opens the USB link with the first page and closes it 10 seconds after the last one (`--idle`), saving first what was still to be saved. The ESP32 does the same: the DSP firmware can hang if the link is up and nobody reads it.

The details are in `docs/usb-protocol.md`.

## Online access

The local address always works. To open it from other networks too:

1. In the Cloudflare dashboard: Workers & Pages, Create application, Import a repository, this one (or your copy). There is nothing to fill in.
2. In the app, on the local network: Setup, Online access. Type the address you got and choose a password.

Do the second right after the first: the server takes the password of the first bridge that connects. That address has the app, and `/test` measures the link.

## Build

```
cd src
python3 make.py
```

This writes `index.html` and `tests/test.html`.

## Tests

Build first, then run them one at a time from the repository root, for example `python3 tests/t_hold.py`. What each one needs is in `tests/README.md`.

## Fonts

The app embeds Barlow and Barlow Semi Condensed, under the SIL Open Font License (`src/fonts/OFL.txt`).
