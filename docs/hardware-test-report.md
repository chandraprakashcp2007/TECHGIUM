# Hardware test report

**Status: DESIGNED — NOT PHYSICALLY VALIDATED.** No row in the second table has been run.

## Tested with software only

| Test | Method | Result |
|---|---|---|
| Both sketches compile for the Uno | [CI job "firmware"](https://github.com/chandraprakashcp2007/TECHGIUM/actions) | Pass |
| Decode both line types, refuse damaged lines | Unit tests with changed bytes | Pass |
| Lost lines, restart, silence, malformed input | Unit tests on the receiver | Pass |
| Reconnect after the port disappears | Unit test with a fake serial port | See [testing report](testing-report.md) |
| Sensor self-test failure and thermometer disagreement | Unit test | Pass |
| Six software faults and bench limits raise events | Unit tests and browser test on the mock bench | Pass |
| Checks clear again after each software fault is removed | Unit tests | Pass |
| Device clock compared with computer clock | Unit test and browser test | Pass |
| Calibration tool finds a known gain and offset, and refuses bad files | Unit test | Pass |
| Live fault becomes a labelled alert | Integration test | Pass |

## To do on real hardware

Fill in this table. Use the resistor bench only.

| # | Test | Pass condition | Result | Date | By |
|---|---|---|---|---|---|
| 1 | Upload `healthhalo_sensors` to a board | No errors | Not run | | |
| 2 | Dashboard connects over USB | "Device connected", 4 readings a second | Not run | | |
| 3 | Voltage against reference meter, 3 points | Within 1% after calibration | Not run | | |
| 4 | Current against reference meter, 3 points | Within 1% after calibration | Not run | | |
| 5 | DS18B20 and NTC against a thermometer | Within 1 °C and 2 °C | Not run | | |
| 6 | Unplug the DS18B20 data wire | FAIL shown, no invented value | Not run | | |
| 7 | Unplug INA219 SDA | FAIL shown, no invented value | Not run | | |
| 8 | Pull and replace the USB cable | Alert, then reconnection | Not run | | |
| 9 | Run for 24 hours | Lost lines below 0.1% | Not run | | |
| 10 | Inject each software fault | Matching event and alert | Not run | | |

The pass limits are proposals for this bench, not standards.
