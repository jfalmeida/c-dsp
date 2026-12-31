# The board for the car, and its box

A 71 x 94 mm perfboard (30 x 25 holes) with a 12 V converter for the DSP, an isolated 5 V converter for the ESP32-S3, and a USB-C socket for the cable to the DSP.

| File | What it is |
|---|---|
| `board.pdf` | The plan, hole by hole: parts, wires, and a page to print at real size |
| `parts.png`, `wires.png` | The same two drawings as pictures |
| `box-base.stl`, `box-lid.stl` | The box, to print |

**State, 31 December 2026:** built, and it runs with the DSP on the bench, both fed by the same 12 V: one hour without a restart or a question without an answer. Not tried yet: 15.5 V at the input, the car, and the box, which has not been printed.

## Parts, seen from above

![The parts, seen from above](parts.png)

## Wires, seen from below

![The wires, seen from below](wires.png)

## What was done differently from the drawings

The drawings are the plan. On the board that was built:

| | Plan | Built |
|---|---|---|
| DFR1015, OUT- | H26 | G26 |
| DFR1015, OUT+ and IN- | One hole each | Two holes each: B26 and C26, H17 and G17 |
| Wire 2 | J26 to H26 | J26 to G26 |
| Wire 3 | H26 to F29 | G26 to F29 |
| Wire 4 | J26 to H17 | G26 to G17 |
| Wire 12 | B26 to D29 | C26 to D29 |
| 22 uF, minus | M16 | L16. Wire 13 is L18 to L16, and wire 14 goes from L18 to V14 |
| Wire 20 | Along row W | Along row A, under the antenna. The Wi-Fi is fine |
| 100 uF | Lying flat | Standing |
| 1 A fuse | A terminal at S29 and U29 | Its two wires soldered there |

L26, the Ctrl pin of the Hi-Link, stays without a wire.

## Rules

- The DSP only sees a USB cable that carries 5 V, and the USB port of these ESP32 boards does not give them. Nor does the 5V pin of the one measured, with a computer on its COM port: that pin is only an input. So the DSP hangs from its own socket: GPIO19 is D-, GPIO20 is D+, and the 5 V come from the converter through a resettable fuse. Never 5 V on a GPIO.
- The ground of the car and the ground of the 5 V are never joined on the board.
- That socket always has 5 V. Only the DSP goes there, never a computer or a charger.
- Measure the 12 V and the 5 V with nothing connected before the DSP and the ESP32 go on.

## The box

![The box, closed](box.png)

- 110.8 x 87.8 x 37.8 mm, in millimetres. The red block in the picture is the fuse holder, which sticks out 20 mm; the dark one is the USB plug.
- ASA, because of the heat in a car. About 62 g and 24 g. No supports: both files are already the right way up.
- Screws for plastic: four M2.5 x 8 for the board and four M3 x 10 for the lid. The bottom is flat, for velcro.
- The board goes in tilted, the USB side first. The fuse holder drops in from above with its wires on.
- It was drawn for this board and these parts: the holes of the perfboard at 85.5 x 63.5 mm, a USB plug of up to 13 x 8 mm, a fuse holder of 43 x 27 x 9 mm. The words on the lid are in Portuguese (CARRO is the car).
- The place of the BOOT button along the board was not measured, so the lid has a slot for it.
