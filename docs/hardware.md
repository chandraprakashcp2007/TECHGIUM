# Hardware prototype

> **DESIGNED — NOT PHYSICALLY VALIDATED.** The sketches compile for the Arduino Uno in
> [CI](https://github.com/chandraprakashcp2007/TECHGIUM/actions). They have never run on a board.
> No sensor has been measured and nothing has been tested on a Raspberry Pi. The receiving software
> is tested with a mock device.

INA219, DS18B20 and NTC → Arduino Uno → USB cable → Raspberry Pi 5 → HEALTHHALO.

## Safety

- Use a resistor load on a current-limited, low-voltage DC supply. **Never connect a lithium cell or
  a vehicle battery.** That needs an engineered, isolated and protected measuring system and a
  qualified supervisor.
- Never do short-circuit, overcharge, over-discharge, puncture or thermal-runaway tests.
- Connect the Arduino to the Pi by USB only. Uno pins are 5 V and Pi GPIO pins are 3.3 V, so a direct
  wire can destroy the Pi.
- Set the supply to 3.3 V and 50 mA before you connect anything. Switch it off before changing wires.

These parts are for the resistor bench. A real cell needs a battery laboratory and its own tester:
see [battery selection](battery-selection.md).

## Parts

| Part | Value | Purpose |
|---|---|---|
| Raspberry Pi 5 and its own power supply | 4 GB or more | Runs HEALTHHALO |
| Arduino Uno R3 and USB cable | | Reads the sensors |
| INA219 board | 0.1 Ω shunt (marked R100) | Voltage and current |
| DS18B20 and a 4.7 kΩ resistor | | Main temperature |
| NTC thermistor and a 10 kΩ resistor | 10 kΩ at 25 °C, beta 3950 | Second temperature |
| Load resistor | 100 Ω, 0.25 W or more | Draws about 33 mA |
| Bench supply | 3.3 V, current limit 50 mA | Source. Not a battery |

## Wiring

```mermaid
flowchart LR
  S[Bench supply + 3.3 V, 50 mA limit] --> P[INA219 VIN+]
  P --> M[INA219 VIN-]
  M --> R[100 ohm load]
  R --> G[Common ground]
  G --- SG[Supply -]
  G --- AG[Arduino GND]
  I[INA219 SDA, SCL] --- U[Arduino A4, A5]
  D[DS18B20 data, 4.7k to 5 V] --- U2[Arduino D2]
  N[NTC to ground, 10k to 5 V] --- U3[Arduino A2]
  AG --- USB[USB cable] --- PI[Raspberry Pi 5]
```

| Arduino pin | Connects to | Note |
|---|---|---|
| 5V | INA219 VCC, DS18B20 VDD, both pull-up resistors | |
| GND | INA219 GND, DS18B20 GND, NTC, supply minus, load | One common ground |
| A4, A5 | INA219 SDA, SCL | Address 0x40 |
| D2 | DS18B20 data | 4.7 kΩ to 5 V |
| A2 | Middle of 10 kΩ and NTC | |
| USB | Raspberry Pi 5 USB port | Power and data |

Tape the DS18B20 and the NTC together next to the load resistor. HEALTHHALO warns when they differ by
more than 3 °C.

## Firmware

| Sketch | Use |
|---|---|
| [healthhalo_sensors](../hardware/arduino/healthhalo_sensors/healthhalo_sensors.ino) | Full sensor set. Needs the OneWire library |
| [healthhalo_node](../hardware/arduino/healthhalo_node/healthhalo_node.ino) | No sensor boards: A0 reads a divider, A1 a 10 Ω shunt |

Both send the same lines, so the Pi software is the same.

Compile and upload with the Arduino IDE: install the OneWire library, choose **Arduino Uno** and the port,
then **Upload**. Or use the command line:

```
arduino-cli core install arduino:avr
arduino-cli lib install OneWire
arduino-cli compile --fqbn arduino:avr:uno hardware/arduino/healthhalo_sensors
arduino-cli upload --fqbn arduino:avr:uno --port COM3 hardware/arduino/healthhalo_sensors
```

The current range is 400 mA, which suits this bench. The firmware reports FAIL above it.

## Line protocol

115200 baud, ASCII, four `HH1` lines and one `HH2` line per second:

```text
$HH1,<device>,<seq>,<ms>,<mV>,<mA>,<centi-degC>,<flag>*<checksum>
$HH2,<device>,<seq>,<NTC centi-degC>,<current sensor>,<temperature sensor>,<calibration>*<checksum>
```

| Field | Meaning |
|---|---|
| `device` | 1–24 letters, digits, `_` or `-` |
| `seq` | Counts up by one. A jump means lost lines; a step back means a restart |
| `ms` | Device time since start. The Uno has no real-time clock |
| `mV`, `mA`, `centi-degC` | Decimal number, or `NA` when there is no reading |
| `flag` | `-`, or the name of a fault injected on purpose |
| sensor states | `OK`, `FAIL`, or `NA` when not fitted |
| `calibration` | Name of the calibration record, or `none` |
| `checksum` | XOR of every byte between `$` and `*`, as two hex digits |

The Pi counts malformed lines, failed checksums, lost lines and restarts. It drops damaged lines and
never fills in missing values. It adds its own arrival time to spot a silent link, and reconnects
after a cable is pulled (every 2 s, up to 30 times). XOR catches accidental damage, not deliberate
changes.

## Raspberry Pi setup

1. Install Raspberry Pi OS 64-bit and [uv](https://docs.astral.sh/uv/).
2. Copy the project to `/home/pi/healthhalo` and run `uv sync` there.
3. Allow serial access: `sudo usermod -aG dialout $USER`, then log in again.
4. Run `uv run python -m healthhalo serve` and open <http://127.0.0.1:8765> on the Pi.
5. In **Live monitoring**, enter the port (often `/dev/ttyACM0`; `COM3` on Windows) and select
   **Connect**.

To start it with the Pi, use [healthhalo.service](../hardware/raspberry-pi/healthhalo.service). The
dashboard shows sign-in codes in demo mode, so it listens only on the Pi itself.

## Calibration

Do this before trusting any value. You need a reference multimeter better than the INA219.

1. With the supply off, note the sensor's current. This is the offset.
2. Set at least three currents between 5 mA and 45 mA by changing the resistor. Write down the
   reference and the sensor value for each.
3. Put them in a CSV file with the columns `quantity,reference,sensor,reference_uncertainty`. Quantity is
   `current_ma` or `voltage_mv`. Then run `uv run python -m healthhalo calibrate --file points.csv`. It
   prints the two lines to paste into the sketch and the uncertainty that remains.
4. Give the record a name, for example `cal-2027-01-15`, and set `CALIBRATION`. HEALTHHALO shows it.
5. Compare the DS18B20 and the NTC with a thermometer at two temperatures.
6. Repeat once on another day. The change is your drift.

Readings from a real device are also saved as CSV in `data/app/recordings/`, with the arrival time and
the calibration name. **Download readings** in Live monitoring gives the same data.

## Troubleshooting

| What you see | Likely reason | Do this |
|---|---|---|
| Port not found | Cable is power-only, or wrong port | Use a data cable. Run `ls /dev/ttyACM*` |
| Permission denied | User is not in `dialout` | Repeat setup step 3 and log in again |
| Current sensor FAIL | SDA and SCL swapped, no 5 V, other address, over 400 mA | Check the wiring table |
| Temperature sensor FAIL | Missing 4.7 kΩ resistor or loose data wire | Check D2 |
| NTC shows no reading | Open or shorted divider | Measure A2. It should be near 2.5 V at 25 °C |
| Sensors disagree | Placed apart, or wrong beta value | Move them together. Check the NTC datasheet |
| Many failed checksums | Wrong baud rate or bad cable | Use 115200 and a short cable |
| "Learning baseline" stays | Fewer than 40 samples so far | Wait 10 seconds |

## Bench limits

[config/alerts.yaml](../config/alerts.yaml) raises a CRITICAL alert above 50 mA, 3.6 V or 60 °C. These
values belong to this resistor bench. They are not battery safety limits.

A bench signal always gives **Prediction withheld** for state of health, because the circuit is not a
battery.

## Test report

[Hardware test report](hardware-test-report.md) lists what was tested with the mock device and the
physical tests still to do.
