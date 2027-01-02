# c-dsp

A web app to control a miniDSP C-DSP 8x12 DL from a browser, made for a car touchscreen and a phone. It does what the official plugin does for day-to-day tuning (levels, delays, crossovers, EQ, routing, presets, volume) and reads the tuning back from the DSP, so there is no "synchronize" step.

This is a personal project. It is not made or supported by miniDSP, Dirac or McIntosh.

## Status

31 December 2026:

| Part | Tried on the real thing | Still to be tried |
|---|---|---|
| The app and `dsp_lab.py` on a Mac, with a real C-DSP (firmware 2.11, on the bench, no amplifiers) | Reading the four presets, changing preset, volume, mute, playing without saving, saving. A whole tuning sent and saved in about 9 s, equal when read back, and still there after a power cut. The sound of the 12 outputs, measured: gain, polarity, delay, EQ, all-pass and crossovers do what the app shows (within 0.2 dB) | With amplifiers and in the car. The input filters and the compressor were not measured |
| Dirac Live through `dirac/`, with the USB carried over TCP inside one Mac | It connects and exports (7 channels in about 2 s), also from the button in the app. The app reads and draws the filters it left | Over Wi-Fi |
| Online access on Cloudflare | The app on a phone, with the real DSP on the Mac | In the car |
| The firmware of the ESP32-S3 (`esp32/`), version 0.3.2 (0.4.0, with the crosstalk cancelling, is not on the board yet) | On its board: it starts, joins the network and finds it again, serves the app, reads and writes the DSP, is updated over Wi-Fi and is reached through the server. One hour without a restart | Days of use, Dirac mode |
| The board for the car (`board/`) | Built, and it feeds the DSP and the ESP32 from 12 V on the bench | 15.5 V, and the car |
| Its box (`board/`) | Nothing: it is drawn, not printed | All of it |

The protocol comes from reading the official plugin (v1.14) and the firmware of the DSP, and was then checked on the real one.

## Before writing to a real DSP

- **Amplifiers off for the first writes, and for any test on the bench.** A wrong crossover can destroy a tweeter.
- Copy the presets first: `python3 dsp_lab.py backup`. It does not copy the Dirac filters.
- One program at a time: this app, the official plugin or Dirac Live.

## What is here

| Path | What it is |
|---|---|
| `index.html` | The app, one self-contained file. This is what the ESP32 serves. |
| `dsp_lab.py` | Test bench for a computer: a fake DSP, or a bridge to the real one over USB. Python 3.8 or newer, no packages. |
| `src/` | Source of the app and `make.py`, which builds `index.html`. |
| `server/`, `wrangler.jsonc` | The server for online access: a Cloudflare Worker that joins the pages and the car. |
| `dirac/` | Dirac Live without the DSP on its own USB port: carries the USB of the official Dirac program over TCP. For a Mac. |
| `esp32/` | The firmware of the ESP32-S3. How to build it, install it, set it up and follow its log is in `esp32/README.md`. |
| `board/` | The board for the car, hole by hole, and the box to print (STL). |
| `tests/` | The scripts used to check the app against the fake DSP. How to run them is in `tests/README.md`. |
| `docs/usb-protocol.md` | Protocol notes: USB frames, addresses, reading a preset back, what the ESP32 must do. |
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

`real` talks to the DSP through `dirac/usbhost`, which it builds the first time (it needs Apple's command line tools: `xcode-select --install`). `--helper` goes through the helper that ships inside the official plugin instead: slower, and without the Dirac filters. With `--write`, the bridge holds the volume to the limit set in the app (Setup, Limits; -10 dB until somebody changes it), and `--cap` can make it lower.

The fake DSP starts from `factory.xml`, if that file is beside `dsp_lab.py`: a configuration saved by the official plugin with nothing changed. The file is not in this repository. Without it the fake DSP starts empty, and the app shows `Go live` instead of reading a preset.

## The board for the car

A perfboard with a 12 V converter for the DSP, an isolated 5 V converter for the ESP32-S3 and a USB-C socket for the cable to the DSP, and a box for it. The drawings, what was built differently, the rules for the 5 V and the STL files are in [board/README.md](board/README.md).

## How the app talks to the DSP

- USB HID frames over a WebSocket at `/ws`, many in one message, answered in one message. Each message says which preset it is for, and the bridge does not write to another one.
- On connect and on each preset change, the app reads the stored preset from the DSP and rebuilds frequencies, Q and gains from the filter coefficients.
- A change is heard at once and saved to the DSP memory after a few seconds without changes (Setup, Saving).
- An output that is turned on only plays after its filters are confirmed. If one fails, it stays off. When a whole tuning is sent, the sound comes back when the DSP has confirmed all of it.
- On the ESP32, a save cut short by the power is finished when it comes back, unless something newer was saved since or another program changed the preset.
- The bridge passes each write on to the other pages, so every open page follows.
- Names, speaker types and pairings are not in the DSP. The bridge keeps them as notes and gives them to each page that connects.
- The Meters page shows two inputs of the DSP on the needles of an amplifier, a McIntosh MC462. Tap a dial to choose its input. The knob on the left is the preset and the one on the right the volume, and they change when they are let go, and the Power Guard light comes on when an input is within 1 dB of full scale.
- **Crosstalk cancelling.** A preset can have two sets of Dirac filters, with and without it. The bridge keeps both, and the XTC key of the Meters page changes from one to the other, with a short silence. The key is there only when the preset in use has both (a program on the local network hands them over, `docs/usb-protocol.md`), and it is grey with Dirac off. On the ESP32 it needs firmware 0.4.0. Not tried yet on the real DSP.
- "Measure with Dirac Live", on the Dirac page, gives the DSP to the official Dirac programs on the Mac (`dirac/`) and takes it back when they end. It needs the official plugin, Dirac Live, a valid licence and the command line tools of Apple. Nothing of the licence or of Dirac is changed.
- The Dirac page shows, for the preset in use, what the microphone measured, the filter Dirac Live left in the DSP and the expected result (the two added). It fills itself. With the filter come the gain and the delay the calibration gave to each channel.
- The measurement is not in the DSP. The bench looks for it in the Dirac Live projects of the computer (`--dirac`, default `~/Dirac/projects`, read only), or a `.liveproject` is opened by hand. Only the averages are kept, and the open pages share them.
- The bench opens the USB link with the first page and closes it 10 seconds after the last one (`--idle`), saving first what was still to be saved. The ESP32 does the same: the DSP firmware can hang if the link is up and nobody reads it.

The details are in `docs/usb-protocol.md`.

## Online access

The local address always works. To open it from other networks too:

1. In the Cloudflare dashboard: Workers & Pages, Create application, Import a repository, this one (or your copy). There is nothing to fill in.
2. In the app, on the local network: Setup, Online access. Type the address you got and choose a password.

Do the second right after the first: the server takes the password of the first bridge that connects. That address has the app, and `/test` measures the link. To change the password or the address later, the app asks for the password in use.

Each push to `main` publishes the server and the online app.

## Build

```
cd src
python3 make.py
```

This writes `index.html` and `tests/test.html`. The app also goes inside the firmware of the ESP32, so build it before the firmware.

## Tests

Build first, then run them one at a time from the repository root, for example `python3 tests/t_hold.py`. What each one needs is in `tests/README.md`.

## Fonts

The app embeds Barlow and Barlow Semi Condensed, under the SIL Open Font License (`src/fonts/OFL.txt`).
