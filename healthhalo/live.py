"""One live monitoring session: read lines, count link errors, check quality, apply the gate."""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from healthhalo.serial_link import LineError, Reading, SoftwareFault, Status, decode, decode_status
from healthhalo.telemetry import Telemetry

MAX_SAMPLES = 20_000
LOG_HEADER = "received_utc,device,sequence,device_ms,voltage_v,current_a,temperature_c,flag\n"
BASELINE = 40


@dataclass
class Event:
    at_s: float
    check: str
    severity: str
    detail: str


class BenchMonitor:
    """Checks for the resistor test circuit, relative to its own first 40 good samples.

    Limits are engineering choices for a steady DC circuit, not battery limits. The voltage to
    current ratio must stay equal to the resistor, which exposes gain faults one sensor cannot.
    """

    def __init__(self, limits: dict | None = None) -> None:
        self.limits = limits or {}
        self.base: list[Reading] = []
        self.recent: list[Reading] = []
        self.period = self.v = self.ratio = self.noise = math.nan

    def update(self, r: Reading, previous: Reading | None) -> dict[str, str]:
        """Active problems as {check: detail}."""
        return self._limits(r) | self._signal(r, previous)

    def _limits(self, r: Reading) -> dict[str, str]:
        """Configured bench limits (config/alerts.yaml). They apply from the first sample."""
        out = {}
        for value, key, name, unit in (
            (abs(r.current_a) * 1000, "max_current_ma", "Current above bench limit", "mA"),
            (r.voltage_v, "max_voltage_v", "Voltage above bench limit", "V"),
            (r.temperature_c, "max_temperature_c", "Temperature above bench limit", "°C"),
        ):
            if key in self.limits and value > self.limits[key]:
                out[name] = f"{value:.2f} {unit}, limit {self.limits[key]:g} {unit}"
        return out

    def _signal(self, r: Reading, previous: Reading | None) -> dict[str, str]:
        good = not (math.isnan(r.voltage_v) or math.isnan(r.current_a)) and r.current_a != 0
        if len(self.base) < BASELINE:
            if good:
                self.base.append(r)
            if len(self.base) == BASELINE:
                v = np.array([x.voltage_v for x in self.base])
                self.v = float(v.mean())
                self.noise = max(float(v.std()), 0.003)
                self.ratio = self.v / float(np.mean([x.current_a for x in self.base]))
                self.period = float(np.median(np.diff([x.ms for x in self.base]))) / 1000
            return {}
        self.recent = [*self.recent[-19:], r]
        v = np.array([x.voltage_v for x in self.recent])
        i = np.array([x.current_a for x in self.recent])
        ok = np.isfinite(v) & np.isfinite(i) & (i != 0)
        out = {}
        if (missing := 1 - ok.mean()) > 0.1:
            out["Missing values"] = f"{missing:.0%} of the last {len(v)} samples have no reading"
        if previous and (gap := (r.ms - previous.ms) / 1000) > 3 * self.period:
            out["Data gap"] = f"{gap:.1f} s without data"
        if ok.sum() >= 10:
            v, i = v[ok], i[ok]
            if abs(shift := v.mean() - self.v) > max(8 * self.noise, 0.02):
                out["Voltage level"] = f"voltage moved {shift * 1000:+.0f} mV from its baseline"
            if (scatter := float(np.std(np.diff(v)) / math.sqrt(2))) > 4 * self.noise:
                out["Voltage noise"] = f"scatter {scatter * 1000:.1f} mV"
            if len(v) >= 20 and np.ptp(v) == 0:
                out["Stuck voltage"] = "20 identical readings"
            if abs(change := float(np.median(v / i)) / self.ratio - 1) > 0.05:
                out["Voltage and current disagree"] = f"V/I changed {change:+.0%} from baseline"
        return out


# assess(telemetry) -> dashboard payload without any rejected number
Assess = Callable[[Telemetry], dict]


class Session:
    def __init__(self, kind: str, label: str, lines: Iterator[str], assess: Assess, bench: bool,
                 limits: dict | None = None, on_event: Callable[[Event], None] | None = None,
                 log: Path | None = None):  # fmt: skip
        self.kind, self.label, self._lines, self._assess = kind, label, lines, assess
        self.limits, self.on_event = limits or {}, on_event
        self.monitor = BenchMonitor(self.limits) if bench else None
        self.status: Status | None = None
        self._status_flags: dict[str, str] = {}
        self.fault = SoftwareFault()
        self.readings: list[Reading] = []
        self.received: list[float] = []  # computer time (UTC) at which each reading arrived
        self.log = log
        self.events: list[Event] = []
        self.active: dict[str, str] = {}
        self.counts = dict.fromkeys(("received", "malformed", "checksum", "lost", "restarts"), 0)
        self.state, self.error = "running", ""
        self.injected_at: float | None = None
        self.latency_s: float | None = None
        self._cache: tuple[int, dict] | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self.last_line_at = time.monotonic()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=3)
        if self.state == "running":
            self.state = "stopped"

    def _run(self) -> None:
        try:
            for line in self._lines:
                if self._stop.is_set():
                    return
                if line:
                    self.feed(line)
                if len(self.readings) >= MAX_SAMPLES:
                    self.state, self.error = "stopped", "sample limit reached"
                    return
            self.state = "finished"
        except Exception as e:  # a lost cable must not take the dashboard down
            self.state, self.error = "error", f"{type(e).__name__}: {e}"

    def feed(self, line: str) -> None:
        with self._lock:
            self.last_line_at = time.monotonic()
            try:
                if line.startswith("$HH2,"):
                    self.status = decode_status(line)
                    return
                r = decode(line)
            except LineError as e:
                self.counts[e.kind] += 1
                return
            self.counts["received"] += 1
            r = self.fault.apply(r)
            previous = self.readings[-1] if self.readings else None
            if previous and r.seq > previous.seq + 1:
                self.counts["lost"] += r.seq - previous.seq - 1
            elif previous and r.seq <= previous.seq:
                self.counts["restarts"] += 1
                self._event(r, "Device restart", "ABSTAIN", "sequence went backwards; data reset")
                self.readings, self.received, self.active, previous = [], [], {}, None
                if self.monitor:
                    self.monitor = BenchMonitor(self.limits)
            self.readings.append(r)
            self.received.append(time.time())
            if self.log:
                self._write(self.log, [len(self.readings) - 1])
            if self.monitor:
                self._track(r, self.monitor.update(r, previous) | self._device(r), "WARNING")
            elif len(self.readings) % 10 == 0:
                found = self._payload()["findings"]
                self._track(r, {f["label"]: f["explains"] for f in found}, None)

    def _device(self, r: Reading) -> dict[str, str]:
        """Problems the device reports itself, and disagreement between its two thermometers."""
        s = self.status
        if s is None:
            return {}
        out = {}
        if s.current_sensor == "FAIL":
            out["Current sensor not responding"] = "the device reports a failed self-test"
        if s.temperature_sensor == "FAIL":
            out["Temperature sensor not responding"] = "the device reports a failed self-test"
        gap = abs(s.ntc_c - r.temperature_c)
        if gap > self.limits.get("temperature_disagreement_c", math.inf):
            out["Temperature sensors disagree"] = f"{gap:.1f} °C apart"
        return out

    def _track(self, r: Reading, now: dict[str, str], severity: str | None) -> None:
        for check, detail in now.items():
            if check not in self.active:
                self._event(r, check, severity or "WARNING", detail)
                if self.injected_at is not None and self.latency_s is None:
                    self.latency_s = r.ms / 1000 - self.injected_at
        for check in self.active.keys() - now.keys():
            self._event(r, check, "CLEARED", "back within limits")
        self.active = now

    def _event(self, r: Reading, check: str, severity: str, detail: str) -> None:
        event = Event(r.ms / 1000, check, severity, detail)
        self.events = [*self.events[-199:], event]
        if self.on_event:
            self.on_event(event)

    def inject(self, name: str | None) -> None:
        with self._lock:
            self.fault.set(name)
            now = self.readings[-1].ms / 1000 if self.readings else 0.0
            self.injected_at, self.latency_s = (now if name else None), None
            if self.readings:
                text = f"software fault: {name}" if name else "software fault removed"
                self._event(self.readings[-1], "Injection", "INFO", text)

    def _write(self, path: Path, rows: list[int]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = not path.exists()
        with path.open("a", encoding="utf-8", newline="\n") as f:
            if new:
                f.write(LOG_HEADER)
            f.writelines(self._row(k) for k in rows)

    def _row(self, k: int) -> str:
        r = self.readings[k]
        at = datetime.fromtimestamp(self.received[k], UTC).isoformat(timespec="milliseconds")
        values = ("" if math.isnan(x) else f"{x:.6g}"
                  for x in (r.voltage_v, r.current_a, r.temperature_c))  # fmt: skip
        return f"{at},{r.device},{r.seq},{r.ms},{','.join(values)},{r.flag}\n"

    def csv(self) -> str:
        with self._lock:
            return LOG_HEADER + "".join(self._row(k) for k in range(len(self.readings)))

    def clock(self) -> dict | None:
        """Device clock against computer clock. Delivery delay hides anything small or short."""
        if self.kind == "replay" or len(self.readings) < 2:
            return None
        device = (self.readings[-1].ms - self.readings[0].ms) / 1000
        computer = self.received[-1] - self.received[0]
        long = computer >= 60
        return {"device_s": round(device, 2), "computer_s": round(computer, 2),
                "difference_s": round(device - computer, 3),
                "drift_percent": round(100 * (device / computer - 1), 3) if long else None}  # fmt: skip

    def telemetry(self) -> Telemetry:
        t = np.array([r.ms for r in self.readings], float) / 1000
        return Telemetry(t, np.array([r.voltage_v for r in self.readings], float),
                         np.array([r.current_a for r in self.readings], float))  # fmt: skip

    def _payload(self) -> dict:
        n = len(self.readings)
        if self._cache is None or self._cache[0] != n:
            self._cache = (n, self._assess(self.telemetry()))
        return self._cache[1]

    def snapshot(self, since: int) -> dict:
        def clean(x: float) -> float | None:
            return None if math.isnan(x) else round(x, 5)

        with self._lock:
            n = len(self.readings)
            since = since if 0 <= since <= n else 0
            silent = time.monotonic() - self.last_line_at
            return {
                "kind": self.kind,
                "label": self.label,
                "state": self.state,
                "error": self.error,
                "device": self.readings[-1].device if n else None,
                "count": n,
                "since": since,
                "samples": [
                    [r.ms / 1000, clean(r.voltage_v), clean(r.current_a), clean(r.temperature_c)]
                    for r in self.readings[since:]
                ],
                "clock": self.clock(),
                "link": self.counts
                | {"silent_s": round(silent, 1) if self.state == "running" else None},
                "active": [{"check": k, "detail": v} for k, v in self.active.items()],
                "events": [vars(e) for e in reversed(self.events)],
                "injected": self.fault.name,
                "status": None
                if self.status is None
                else vars(self.status) | {"ntc_c": clean(self.status.ntc_c)},
                "detection_latency_s": self.latency_s,
                "baseline_ready": self.monitor is None or len(self.monitor.base) >= BASELINE,
                "assessment": self._payload() if n else None,
            }
