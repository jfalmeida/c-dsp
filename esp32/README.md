# The ESP32 in the car

An ESP32-S3 (N16R8: 16 MB of flash, 8 MB of PSRAM) between the browser and the USB port of the C-DSP. It serves the app, keeps the copies of the presets, limits the volume, and connects to the server for online access. It does what `dsp_lab.py real --write` does on a computer, without the official plugin.

**State, 31 December 2026: version 0.3.2 runs on a real board, with the DSP.** Version 0.4.0, of 2 January 2027, keeps the two sets of filters of the crosstalk cancelling (`docs/usb-protocol.md`). It was only tested on a computer, and is not on the board yet.

- Tried on a board: the start, the PSRAM with its error correction, its own network for the first set-up, joining the hotspot of a phone (4 to 13 seconds) and finding it again, the app, the log over Wi-Fi, reading and writing the DSP, one hour without a restart, the hotspot gone for five minutes and back, an update over Wi-Fi, the online access.
- Still to be tried on a board: days of use, Dirac mode, the reset with the button.
- All of that was tested on a computer (the same app, the simulated DSP), and part of it in the emulator of the ESP32-S3.

## Cables

- The port **COM** or **UART** goes to a computer for the first install.
- The DSP does not go to the port marked **USB**: the DSP needs 5 V on the cable, and that port does not give them. It goes to a socket of its own, wired to GPIO19 (D-), GPIO20 (D+), 5 V and ground. Leave the port marked **USB** empty.
- The 5 V have to come from outside, to the 5V pin and to that socket. On the board measured, the 5V pin gives 0.27 V with a computer on **COM**: it is only an input. Do not have a computer on **COM** and another 5 V supply at the same time, unless you have measured that neither feeds the other.
- The whole board, with the power of the car: [board/](../board/README.md).

## Build

With ESP-IDF 5.5:

```
cd src && python3 make.py && cd ../esp32     # the app goes inside the firmware
idf.py build                                 # build/dsp-control.bin
idf.py -p PORT flash                         # only the first time, by cable
```

One file with everything, to install without ESP-IDF (`esptool write-flash 0x0 dsp-control-first.bin`; it erases the settings):

```
python -m esptool --chip esp32s3 merge-bin -o dsp-control-first.bin 0x0 build/bootloader/bootloader.bin 0x8000 build/partition_table/partition-table.bin 0x89000 build/ota_data_initial.bin 0x90000 build/dsp-control.bin
```

## First use

1. Give it power. It opens a network called **DSP control**, without a password.
2. Join it with a phone. The page opens by itself; if not, open `http://192.168.4.1`.
3. Choose the network of the car (the hotspot of the phone) and type its password. The online access can be set there too.
4. The device leaves its own network and joins that one. If it cannot in a minute, **DSP control** comes back, to try again.

The ESP32-S3 only has **2.4 GHz** Wi-Fi. A hotspot on 5 GHz does not show in the list: on Android, change its band, or turn on the option for compatibility.

The local address is in the app: Setup, This device. It also shows there when the app is opened through the server.

## Start again without a cable

With the device on, hold **BOOT** for 10 seconds. It forgets the network and the online access, and opens **DSP control** again. The notes, the copies of the presets and the DSP stay as they are. (BOOT held while the power comes on is something else: the chip waits for a cable. Take the power off and on.)

## Updates

Setup, This device, Update, on the local network: choose `dsp-control.bin`. It asks for the password of the online access, if there is one. Without one, anybody on that network can do it. A bar shows how much was sent, then the restart. The DSP does not have to be on.

The version before stays in the flash. The new one is taken as good after one minute on the network. If the power goes before that, or it does not get to the network in five minutes, the one before comes back. Another update has to wait for that minute.

## Dirac Live

For a Mac with the official plugin and Dirac Live, on the same network as the device. The programs of miniDSP and Dirac run there, with their own licence; only the USB cable is replaced by the network.

1. In the app: Dirac, **Measure with Dirac Live**. What was waiting is saved, and the DSP is given away. The pages only show.
2. On the Mac: `cd dirac && ./dirac.sh ADDRESS open`, with the local address of the device (Setup, This device). It can be started first: it waits for the button.
3. Measure and export. To end, close Dirac Live or press Stop in the app, which waits for an export to finish.

TCP port 5334 is only open in this mode, and takes one computer. It has no password: whoever is on that network could take the DSP during it. It closes if no computer comes in five minutes, or 10 seconds after the last one left. Commands `11` and `24`, which can leave the DSP without a program, are refused and end the mode. Everything else passes as it is. The device takes no update and no change of network meanwhile.

If the hotspot does not let two devices see each other, this cannot work there. Not tried on a real board yet.

## The log

`/log` on the local address: the last errors, which stay without power, and what happened since it started, which does not: the last messages with the DSP and, in the lines with `-`, things like "on the network" or "the DSP is there". It is always on. All of it is in memory only, except new errors, at most 10 an hour. No password or key goes there.

To follow it live, without a cable: `/log?after=START.PLACE` gives only what is new, up to 12 kB. Its first line has the start number and the place to ask for next. `/log?after=0.0` begins.

## Files

| File | What |
|---|---|
| `main/hub.c` | Owns the DSP: pages, copies, saving, volume, notes, what to do after a power cut |
| `main/raw.c` | Dirac mode |
| `main/net.c`, `main/setup.c` | The pages: HTTP, WebSocket, the first set-up |
| `main/tunnel.c` | Online access |
| `main/trace.c` | The log |
| `main/usb.c`, `main/wifi.c`, `main/plat.c` | What is only of the ESP32: USB, Wi-Fi, settings, updates, the button |
| `host/host.c` | The same bridge as a program for a computer (`tests/t_esp.py`) |
| `host/emu.c` | Instead of `usb.c` and `wifi.c`, for the emulator (`tests/t_emu.py`) |
