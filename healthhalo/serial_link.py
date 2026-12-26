"""Line protocol for Arduino to Raspberry Pi over USB serial, with mock and replay sources.

    $HH1,<device>,<seq>,<ms>,<mV>,<mA>,<centi-degC>,<flag>*<XOR checksum, 2 hex digits>

NA marks a reading the device could not take. <flag> is "-" or a fault the device injected itself.
Specification: docs/hardware.md
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Literal, get_args

import numpy as np

from healthhalo.telemetry import Telemetry

RECONNECT_TRIES = 30
RECONNECT_WAIT_S = 2.0
Fault = Literal["dropout", "stuck", "offset", "noise", "drift", "gain"]
FAULTS: tuple[str, ...] = get_args(Fault)
_LINE = re.compile(
    r"^\$(HH1,([A-Za-z0-9_-]{1,24}),(\d{1,10}),(\d{1,10}),([^,*]{1,12}),([^,*]{1,12}),"
    r"([^,*]{1,12}),([A-Za-z0-9_-]{1,16}))\*([0-9A-Fa-f]{2})$"
)
_AUX = re.compile(
    r"^\$(HH2,([A-Za-z0-9_-]{1,24}),(\d{1,10}),([^,*]{1,12}),(OK|FAIL|NA),(OK|FAIL|NA),"
    r"([A-Za-z0-9_-]{1,16}))\*([0-9A-Fa-f]{2})$"
)
_NUMBER = re.compile(r"^-?\d{1,7}(\.\d{1,4})?$")


class LineError(ValueError):
    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind  # "malformed" or "checksum"


@dataclass(frozen=True)
class Reading:
    device: str
    seq: int
    ms: int
    voltage_v: float  # NaN when not available
    current_a: float
    temperature_c: float
    flag: str = "-"


def checksum(body: str) -> str:
    x = 0
    for byte in body.encode("ascii"):
        x ^= byte
    return f"{x:02X}"


def encode(r: Reading) -> str:
    def number(x: float, scale: float) -> str:
        return "NA" if math.isnan(x) else f"{x * scale:.2f}"

    body = (
        f"HH1,{r.device},{r.seq},{r.ms},{number(r.voltage_v, 1000)},"
        f"{number(r.current_a, 1000)},{number(r.temperature_c, 100)},{r.flag}"
    )
    return f"${body}*{checksum(body)}"


def decode(line: str) -> Reading:
    match = _LINE.match(line.strip())
    if not match:
        raise LineError("malformed")
    if checksum(match[1]) != match[9].upper():
        raise LineError("checksum")

    def number(text: str, scale: float) -> float:
        if text == "NA":
            return math.nan
        if not _NUMBER.match(text):
            raise LineError("malformed")
        return float(text) / scale

    return Reading(match[2], int(match[3]), int(match[4]), number(match[5], 1000),
                   number(match[6], 1000), number(match[7], 100), match[8])  # fmt: skip


@dataclass(frozen=True)
class Status:
    """Second temperature and self-test, sent about once a second: $HH2,...

    $HH2,<device>,<seq>,<NTC centi-degC>,<current sensor>,<temperature sensor>,<calibration>*<XOR>
    """

    device: str
    seq: int
    ntc_c: float
    current_sensor: str  # OK, FAIL or NA (not fitted)
    temperature_sensor: str
    calibration: str  # name of the calibration record, or "none"


def encode_status(s: Status) -> str:
    ntc = "NA" if math.isnan(s.ntc_c) else f"{s.ntc_c * 100:.0f}"
    body = f"HH2,{s.device},{s.seq},{ntc},{s.current_sensor},{s.temperature_sensor},{s.calibration}"
    return f"${body}*{checksum(body)}"


def decode_status(line: str) -> Status:
    match = _AUX.match(line.strip())
    if not match or not (match[4] == "NA" or _NUMBER.match(match[4])):
        raise LineError("malformed")
    if checksum(match[1]) != match[8].upper():
        raise LineError("checksum")
    ntc = math.nan if match[4] == "NA" else float(match[4]) / 100
    return Status(match[2], int(match[3]), ntc, match[5], match[6], match[7])


class SoftwareFault:
    """Alters readings in software for a demonstration. Not a model of a real failed sensor."""

    def __init__(self) -> None:
        self.name: str | None = None
        self._rng = np.random.default_rng()
        self._held: float | None = None
        self._count = 0

    def set(self, name: str | None) -> None:
        if name is not None and name not in FAULTS:
            raise ValueError(f"unknown fault {name!r}")
        self.name, self._held, self._count = name, None, 0

    def apply(self, r: Reading) -> Reading:
        self._count += 1
        match self.name:
            case None:
                return r
            case "dropout":
                lost = self._rng.random() < 0.5
                r = replace(r, voltage_v=math.nan, current_a=math.nan) if lost else r
            case "stuck":
                self._held = r.voltage_v if self._held is None else self._held
                r = replace(r, voltage_v=self._held)
            case "offset":
                r = replace(r, voltage_v=r.voltage_v + 0.1)
            case "noise":
                r = replace(r, voltage_v=r.voltage_v + float(self._rng.normal(0, 0.03)))
            case "drift":
                r = replace(r, voltage_v=r.voltage_v + 0.001 * self._count)
            case "gain":
                r = replace(r, current_a=r.current_a * 1.2)
        return replace(r, flag=self.name)


def mock_bench(seed: int = 0, period_s: float = 0.25, realtime: bool = True) -> Iterator[str]:
    """SYNTHETIC lines imitating a 3.3 V supply across a 100 ohm resistor. Not a battery.

    About 1 line in 200 is damaged and 1 in 200 is lost, to exercise error handling.
    """
    rng = np.random.default_rng(seed)
    seq = 0
    while True:
        volts = 3.3 + 0.004 * math.sin(seq / 40) + rng.normal(0, 0.0015)
        amps = volts / 100 + rng.normal(0, 0.00004)
        temp = 27 + 0.3 * math.sin(seq / 200) + rng.normal(0, 0.05)
        line = encode(Reading("mock-bench", seq, int(seq * period_s * 1000), volts, amps, temp))
        fate = rng.random()
        if fate < 0.005:
            line = line[:-6] + "?" + line[-5:]
        if fate < 0.995:
            yield line
        if seq % 4 == 0:
            yield encode_status(Status("mock-bench", seq, temp + 0.2, "OK", "OK", "none"))
        seq += 1
        if realtime:
            time.sleep(period_s)


def replay(tel: Telemetry, device: str, speed: float, realtime: bool = True) -> Iterator[str]:
    """Send a recorded discharge through the same protocol, faster than real time."""
    previous = float(tel.t[0])
    for k, (t, v, i) in enumerate(zip(tel.t, tel.v, tel.i, strict=True)):
        if realtime:
            time.sleep(min(1.0, max(0.0, float(t) - previous) / speed))
        previous = float(t)
        yield encode(Reading(device, k, int(t * 1000), float(v), float(i), math.nan))


def serial_port(port: str, baud: int = 115200) -> Iterator[str]:
    """Lines from a real device. Yields "" on a read timeout so the caller can stop."""
    import serial  # loaded only when a real device is used

    opened = False
    failures = 0
    while True:
        try:
            with serial.Serial(port, baud, timeout=1) as link:
                opened, failures = True, 0
                while True:
                    yield link.readline(200).decode("ascii", errors="replace").strip()
        except serial.SerialException:
            failures += 1
            if not opened or failures > RECONNECT_TRIES:
                raise
            for _ in range(2):  # an unplugged cable: wait, staying responsive to "stop"
                yield ""
                time.sleep(RECONNECT_WAIT_S / 2)
