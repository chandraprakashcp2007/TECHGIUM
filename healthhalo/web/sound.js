// Synthesised sound for the intro. Silent unless the person turns it on.
let audio = null, parts = null;
export const enabled = () => localStorage.getItem("hh-sound") === "on";
export function setEnabled(on) { localStorage.setItem("hh-sound", on ? "on" : "off"); if (!on) stop(); }
export function start() {
  if (!enabled() || audio) return;
  audio = new AudioContext();
  const gain = audio.createGain(), filter = audio.createBiquadFilter(), low = audio.createOscillator(), high = audio.createOscillator(), soft = audio.createGain();
  gain.gain.value = 0; filter.type = "lowpass"; filter.frequency.value = 220; low.type = "sawtooth"; low.frequency.value = 46; high.type = "sine"; high.frequency.value = 180; soft.gain.value = 0.25;
  low.connect(filter); high.connect(soft).connect(filter); filter.connect(gain).connect(audio.destination); low.start(); high.start();
  parts = { gain, filter, low, high };
}
export function drive(power, speed) {
  if (!parts) return;
  const t = audio.currentTime;
  parts.gain.gain.setTargetAtTime(0.02 + power * 0.03 + speed * 0.05, t, 0.2);
  parts.low.frequency.setTargetAtTime(46 + speed * 60, t, 0.2);
  parts.high.frequency.setTargetAtTime(180 + speed * 900, t, 0.25);
  parts.filter.frequency.setTargetAtTime(220 + power * 300 + speed * 1500, t, 0.2);
}
export function stop() {
  if (!audio) return;
  const old = audio; parts.gain.gain.setTargetAtTime(0, old.currentTime, 0.3);
  setTimeout(() => old.close(), 1500); audio = parts = null;
}
