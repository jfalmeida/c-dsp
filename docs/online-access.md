# Online access

State on 25 December 2026: works on the real Cloudflare, with `dsp_lab.py` (simulated DSP) standing in for the ESP32. Measured from a phone, 60 messages: 64 ms typical, 95% within 70 ms, worst 133 ms, none lost, a whole preset in 110 ms. Not measured in the car yet, nor with a real DSP.

## Why
- The browser of the Tesla refuses local addresses. With the car on the phone's hotspot and a server at a 10.x address, it says `ERR_CONNECTION_REFUSED` and the request never reaches the server, even with a name (`nip.io`) that points to it. The same address opens on the phone.
- An address in 198.18.x timed out instead of being refused. That proves nothing, because nobody was there to answer.

## How it works
```
browser in the car --https/wss--> server (Cloudflare) <--wss-- ESP32 or dsp_lab.py --USB--> C-DSP
```
- The bridge (the ESP32, or `dsp_lab.py`) connects outwards and stays connected. No port to open.
- **Local and online at the same time.** Setup, Online access: "Local only" or "Local and online". The local address always works.
- **One password, chosen in the app** on the local page. The bridge keeps a key made from it, never the password. Nothing to fill in at Cloudflare. Once the server has taken it, another password or another address asks for the one in use. Forgotten: hold BOOT on the ESP32, or delete `tunnel.json`.
- The local page only opens at an address, a name without dots, or a name of the local network (`.local`, `.lan`, `.home`, `.internal`). A name from the internet that points there is refused.
- The server (`server/worker.js`) checks who comes in, counts the pages and passes messages on. Every rule about the DSP is in the bridge, so the app behaves the same both ways.
- With no bridge or no DSP, the page says "Car offline" or "DSP offline", refuses changes and says why. Nothing is queued. When it is back, the page reads what is in the DSP.
- Addresses: `/` the app, `/signin` the password, `/test` measures the link.

## Setting up the server
1. An account at cloudflare.com (the free plan is enough).
2. Workers & Pages, Create application, import this repository from GitHub (or your copy), keep the name `c-dsp`, Save and Deploy. The settings are in `wrangler.jsonc`. After that, each push to `main` updates the server.
3. The address looks like `c-dsp.NAME.workers.dev`.
4. Open the app at its local address, Setup, Online access, "Local and online". Type the address and choose a password.
5. Open the address in the car and type the password once.

Do step 4 right after step 2: the server takes the password of the first bridge that shows up. If somebody gets there first, or the password is lost together with the bridge, delete the Worker and start again. To change bridge (from the computer to the ESP32), type the same password in the new one: the newest keeps the place.

## Your own domain
In Cloudflare, in the account that has the domain: the Worker, Settings, Domains & Routes, Add, Custom Domain. Then change the address in the app's Setup and type the password (the same or another), and the one in use. The key depends on the address, so the bridge goes to the old address with the old key, hands over the new one and moves. The old address has to be up at that moment, and the password stops working there afterwards.

## Protocol between the bridge and the server
- `GET /car` with `Authorization: Bearer <key>`. Key = PBKDF2-SHA256 of the password (trimmed, NFC), 50,000 rounds, salt `c-dsp ` + the address of the server in lower case, 32 bytes in hex.
- Answers: 101 comes in, 403 wrong password (try again every 5 minutes), 429 too many wrong ones (5 in 15 minutes per address; pages and bridges are counted apart; repeating the same wrong one does not count).
- **Two bridges:** the newest keeps the place and the other is closed with code 4000. That one tries again every 30 s with `X-Polite: 1`, and the server answers 409 while the other is alive, so they do not keep pushing each other out.
- Binary messages: 2 bytes with the number of the page (big-endian), then the message of the app as it is.
- Text messages from the server: `{"pages":[numbers]}` whenever it changes, `{"key":"ok"}`. From the bridge: `{"key":"<new key>"}` to change the password, which ends every session.
- `ping` as text every 8 s, answered with `pong`. 20 s of silence: hang up and connect again (waiting 1 to 30 s). Pages do the same every 5 s, and the server drops who goes silent.
- Pages that come through the server count for the USB link like the local ones. If the link to the server falls, they stop counting.

## Messages between the app and the bridge
The same on the local network and through the server. The first byte says what it is; under `F0` it is the size of a bare frame.
- `FC` + 2 bytes with a number + **1 byte with the preset** (0 to 3; `FF` = any) + frames: a **parcel** of reads and writes. The app puts everything that is waiting in one parcel and may have two on the way, plus a third just for the periodic questions. The bridge runs it in one go, with no other page in between, and **always** answers once: `FC`, the same number and, for each frame, 1 byte with the size of the reply (0 = none) and the reply. If the DSP misses three in a row, the rest is not tried and comes back as 0.
  - **The preset protects the writes.** Before `13`, `30`, `19` and the stamps, the bridge reads `FFD8`. If the DSP is on another preset (knob, remote), it does not write and the reply is one byte, `FE`. If the DSP does not say which preset it is on, it does not write either, and there is no reply (size 0).
  - With a delay of 160 ms, reading a preset takes 0.2 s and opening the app 1.3 s.
  - A write without an answer: nobody knows what the DSP has. The bridge sends `07 02` in the copies and the pages read again. Only `01` is a yes: with `00` or `FF` nothing was saved, and what was waiting goes on waiting. A parcel without an answer for 8 s: the app takes the link as lost.
  - A newer value takes the place of an older one of the same thing that has not left yet.
- `F8 from to` (half dB down from the maximum, as in command `42`): **volume**. The bridge goes down at once and up in steps every 50 ms: 6 dB below -40 dB, 3 dB below -25 dB, 1.5 dB from there. The bridge does the ramp, not the page, so a slow or broken link cannot make a jump. If the volume is not where the page thinks, nothing is done and the answer is `F8 0 volume`. Turning the knob on the way up stops it. Normal answer: `F8 1 to`.
- `04 42 FF ss`: subwoofer only. The bridge puts the volume the DSP has at that moment in place of `FF`.
- `FE` + one or more frames: a copy of what another page, or the bridge, wrote.
- `FD` + JSON: notes between pages (see `usb-protocol.md`).
- `FA`: crosstalk cancelling (see `usb-protocol.md`).
- `FB` + JSON: state and settings of the bridge. Every page gets `{"dsp":true|false,"ro":…}`. Local pages also get `on`, `host`, `set`, `st`, `n`, and change them with `{"on","url","pw"}`; the key is never sent. A page that came through the server cannot change these settings. It can send measurements (`res`) and use Dirac mode.
- **Dirac mode.** `FB {"dirac":true}` from any page starts it, `FB {"dirac":false}` ends it. The bridge saves what is pending, releases the DSP and gives it whole to the official Dirac programs. Every `FB {"dsp":false,…}` carries `"dirac"`: `start`, `on`, `end` (it waits until nothing was written for 1.5 s) or empty. If it does not start, or the link ends within 1.5 s of a write, the pages get `{"said":"fake"|"ro"|"plugin"|"cut"|"fail","why":…}`. On the way out the bridge throws the preset copies away, because Dirac does not change the stamps, and sends `03 45 1C`, which ends the test signal if it was left playing. The ESP32 does the same, with TCP port 5334 open on the local network only while the mode is on, for one computer (`esp32/README.md`). It also says `over`, when the DSP went away or the computer sent `11` or `24`.

## Rules of the pages
- With no DSP or no link, the controls are locked. Also while the page reads the preset.
- A hidden page disconnects after 30 s and comes back when it is looked at, so a phone in a pocket does not keep the USB link up.
- A visible page that nobody touches for 2 minutes lets go of the DSP ("Paused") and only shows, until Reconnect is pressed (or the page is looked at again after being out of sight). The time is in Setup, Pause (0 = never) and is the same for every page. Unsaved changes are saved first. It does not happen with a solo or "listen without EQ" on, because those end when the page leaves.
- After 5 minutes without a touch, the periodic questions through the server drop to one per second.
- Changing to a preset this browser has never read: no sound until it is read, and it asks before playing if a tweeter has no protection.
- Settings shared by every page, in the `set` note: `hold`, `nap`, `cap` (loudest volume), `guard` (lowest tweeter high-pass) and `t`, the time of the change. The newest wins. If the bridge loses the note, a page that has it sends it again.
- Undo only takes back what this page did.

## Security
- The bridge only lets through the commands the app uses: `05 08 14 31 38 39 3D`, `13 17 19 25 30 34 35 3F 42`, and `04` only to `FFE7`, `FF80`, `FF86` (6 bytes) and the four stamps (8 bytes). Never `11` or `24`.
- The volume is limited in the bridge too, not only in the app: it takes `cap` from the `set` note, or -10 dB while there is none. The ESP32 does the same.
- Session: a signed cookie, one year, for this site only. "Sign out of this browser" in Setup deletes it; a new password ends them all. Another site cannot use it (the server checks the origin).
- `tunnel.json` (beside `dsp_lab.py`) holds the key and is not in the repository.

## Limits of the free plan
100,000 requests a day, and 20 incoming messages count as one. An open page sends at most one parcel every 120 ms, two messages with the answer, so it takes at least 33 hours to use up a day. A hidden or paused page sends nothing.

## To do
1. Measure in the car (`/test`). Goal: half of the answers under 200 ms and 95% under 600 ms. The numbers go to `measurements.jsonl`.
2. Test while driving, with breaks in the network.
3. The firmware of the ESP32 (`esp32/`) on a real board.
