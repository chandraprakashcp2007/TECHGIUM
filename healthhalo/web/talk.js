// HALO AI chat, voice notes and playback. Audio is handled in memory only.
import { act, api, card, h, note, pick, pill, recordingControls, request, state, toast, when } from "./kit.js";

let status = null, playing = null;
export const voiceReady = async () => (status ??= await api("/api/voice"));
export async function speech(text, language) {
  const r = await request("/api/voice/speak", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, language }) });
  return r.blob();
}
export function playBlob(blob) {
  playing?.pause();
  playing = new Audio(URL.createObjectURL(blob));
  playing.onended = () => URL.revokeObjectURL(playing.src);
  return playing.play();
}
// A voice installed on this device, used when the server has no speech model. Online browser voices
// are not used, because they would send the text to another company.
const deviceVoice = (language) => globalThis.speechSynthesis?.getVoices().find((v) => v.localService && v.lang.toLowerCase().startsWith(language));
export const canSpeak = (voices, language) => !!voices[`tts-${language}`] || !!deviceVoice(language);
globalThis.speechSynthesis?.getVoices(); // the first call only starts loading the list
export async function play(text, language, saveAs) {
  const own = status?.[`tts-${language}`] ? null : deviceVoice(language);
  if (own && !saveAs) { const u = new SpeechSynthesisUtterance(text); u.voice = own; u.lang = own.lang; speechSynthesis.cancel(); speechSynthesis.speak(u); return; }
  const blob = await speech(text, language);
  if (!saveAs) return playBlob(blob);
  const a = h("a", { href: URL.createObjectURL(blob), download: saveAs }); a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// --- microphone to 16 kHz mono WAV ------------------------------------------------------------
export function wav(samples, rate) {
  const out = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const put = (at, text) => [...text].forEach((c, k) => out.setUint8(at + k, c.charCodeAt(0)));
  put(0, "RIFF"); out.setUint32(4, 36 + samples.length * 2, true); put(8, "WAVEfmt "); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); put(36, "data"); out.setUint32(40, samples.length * 2, true);
  samples.forEach((v, k) => out.setInt16(44 + k * 2, Math.max(-1, Math.min(1, v)) * 32767, true));
  return new Blob([out], { type: "audio/wav" });
}
export async function toWav(blob) {
  const audio = new AudioContext();
  try {
    const data = await audio.decodeAudioData(await blob.arrayBuffer());
    const length = Math.ceil(Math.min(data.duration, 29) * 16000);
    const off = new OfflineAudioContext(1, Math.max(1, length), 16000), src = off.createBufferSource();
    src.buffer = data; src.connect(off.destination); src.start();
    return wav((await off.startRendering()).getChannelData(0), 16000);
  } finally { audio.close(); }
}
let recorder = null;
export async function record(onDone) {
  if (!navigator.mediaDevices) throw new Error("This browser cannot record on this address.");
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { throw new Error("The microphone is not available. Allow it in the browser and try again."); }
  const parts = []; recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (e) => parts.push(e.data);
  recorder.onstop = async () => { clearTimeout(limit); stream.getTracks().forEach((t) => t.stop()); recorder = null; try { await onDone(await toWav(new Blob(parts))); } catch (e) { toast(e.message, "stop"); onDone(null); } };
  const limit = setTimeout(() => recorder?.stop(), 28000);
  recorder.start();
}
export const stopRecording = () => recorder?.stop();
export const recording = () => recorder !== null;
const listen = async (blob, language) => (await (await request(`/api/voice/listen?language=${language}`, { method: "POST", headers: { "Content-Type": "audio/wav" }, body: blob })).json()).text;

// --- chat -------------------------------------------------------------------------------------
const SUGGEST = { en: ["How is my battery?", "Is the data reliable?", "Why was the prediction withheld?", "How long will the battery last?", "What should I inspect?"],
  ta: ["என் பேட்டரி health இப்போ எப்படி இருக்கு?", "தரவு நம்பகமானதா?", "கணிப்பு ஏன் நிறுத்தப்பட்டது?", "என்ன சரிபார்க்க வேண்டும்?"],
  tanglish: ["battery health ippo epdi irukku", "data nambalama", "yen prediction illa", "enna check pannanum"] };
const bubble = (m, voices) => h("div", { class: `bubble ${m.role}` }, h("p", { lang: /[\u0B80-\u0BFF]/.test(m.text) ? "ta" : "en" }, m.text),
  m.role === "halo" ? h("div", { class: "meta" }, m.meta.withheld ? pill("stop", "Withheld") : null, ...(m.meta.sources ?? []).map((x) => h("span", {}, `${x.kind[0].toUpperCase()}${x.kind.slice(1)}: ${x.text}`)),
    h("button", { type: "button", class: "text", disabled: !canSpeak(voices, m.meta.language === "ta" ? "ta" : "en") || m.meta.language === "tanglish", onclick: act(() => play(m.text, m.meta.language === "ta" ? "ta" : "en")) }, "Listen")) : null);

export async function halo() {
  const [rows, voices] = await Promise.all([api("/api/chat"), voiceReady()]);
  const log = h("div", { class: "log", role: "log", "aria-live": "polite" }, rows.map((m) => bubble(m, voices)));
  const input = h("input", { "aria-label": "Your question", placeholder: "Ask in English, தமிழ் or Tanglish", maxlength: "500", autocomplete: "off" });
  const down = () => { log.scrollTop = log.scrollHeight; };
  async function ask(text, aloud) {
    if (!text.trim()) return;
    input.value = ""; log.querySelector(".empty")?.remove(); log.append(bubble({ role: "user", text }, voices)); down();
    try {
      const { text: reply, ...meta } = await api("/api/chat", { ...pick, text });
      log.append(bubble({ role: "halo", text: reply, meta }, voices)); down();
      if (aloud && meta.language !== "tanglish") await play(reply, meta.language === "ta" ? "ta" : "en").catch(() => {});
    } catch (e) { log.append(h("p", { class: "banner stop" }, e.message)); down(); }
  }
  if (!rows.length) log.append(h("div", { class: "empty" }, h("h2", {}, "HALO AI"), h("p", {}, "EV Battery Intelligence Assistant. It answers from checked data and says so when there is none.")));
  const spoken = h("select", { "aria-label": "Spoken language" }, h("option", { value: "ta" }, "தமிழ்"), h("option", { value: "en" }, "English"));
  if (state.user.language === "en") spoken.value = "en";
  const mic = h("button", { type: "button", class: "ghost", disabled: !voices[`asr-${spoken.value}`], onclick: async () => {
    if (recording()) { stopRecording(); return; }
    try { await record(async (blob) => { mic.textContent = "Speak"; mic.classList.remove("rec"); if (blob) await listen(blob, spoken.value).then((t) => ask(t, true)).catch((e) => toast(e.message, "stop")); }); mic.textContent = "Stop"; mic.classList.add("rec"); } catch (e) { toast(e.message, "stop"); }
  } }, "Speak");
  setTimeout(down);
  return [card("c12", null, h("p", { class: "muted" }, "Answers are about this recording:"), recordingControls(() => state.rerender())),
    card("c12 chat", null, log, h("div", { class: "chips" }, SUGGEST[state.user.language].map((q) => h("button", { type: "button", class: "chip", onclick: () => ask(q) }, q))),
      h("form", { class: "ask", onsubmit: (e) => { e.preventDefault(); ask(input.value); } }, input, h("button", {}, "Ask"), mic, spoken)),
    h("div", { class: "controls" }, h("button", { type: "button", class: "ghost", onclick: act(async () => { await api("/api/chat/clear", {}); state.rerender(); }) }, "Clear history")),
    note("HALO AI selects a prepared answer and fills in values from the system. It does not decide battery health. It can misread a question; check the source line.")];
}

// --- voice notes -------------------------------------------------------------------------------
const notes = [];
export async function voice() {
  const [rows, voices] = await Promise.all([api("/api/chat"), voiceReady()]);
  const language = h("select", {}, h("option", { value: "ta" }, "தமிழ் (Tamil)"), h("option", { value: "en" }, "English"));
  if (state.user.language === "en") language.value = "en";
  const button = h("button", { type: "button", onclick: async () => {
    if (recording()) { stopRecording(); return; }
    const lang = language.value;
    try { await record((blob) => { if (blob) notes.unshift({ blob, lang, at: Date.now() / 1000 }); state.rerender(); }); button.textContent = "Stop recording"; button.classList.add("rec"); } catch (e) { toast(e.message, "stop"); }
  } }, "Record a voice note");
  const upload = h("input", { type: "file", accept: "audio/*", onchange: async (e) => { try { notes.unshift({ blob: await toWav(e.target.files[0]), lang: language.value, at: Date.now() / 1000 }); state.rerender(); } catch { toast("This audio file cannot be read.", "stop"); } } });
  const one = (n) => h("li", { class: "stack" }, h("div", { class: "controls" }, h("b", {}, `${n.lang === "ta" ? "Tamil" : "English"} note, ${when(n.at)}`),
    h("button", { type: "button", class: "ghost", onclick: act(() => playBlob(n.blob)) }, "Play"),
    h("button", { type: "button", disabled: !voices[`asr-${n.lang}`], onclick: act(async () => { n.text = await listen(n.blob, n.lang); const { text, ...meta } = await api("/api/chat", { ...pick, text: n.text }); n.answer = text; n.reply = meta.language; state.rerender(); await play(text, meta.language === "ta" ? "ta" : "en").catch(() => {}); }) }, "Ask HALO AI"),
    h("button", { type: "button", class: "ghost", onclick: () => { notes.splice(notes.indexOf(n), 1); state.rerender(); } }, "Delete")),
    n.text ? h("p", {}, h("b", {}, "Heard: "), n.text) : null, n.answer ? h("p", {}, h("b", {}, "Answer: "), n.answer) : null);
  return [card("c12", null, h("div", { class: "controls" }, h("label", {}, "Language", language), button, h("label", {}, "Or choose an audio file", upload)),
    voices["asr-ta"] ? null : h("p", { class: "banner" }, "Voice input is not installed. Run: python -m healthhalo voice-models"),
    note("Up to 28 seconds. Notes stay in this browser tab and disappear when it closes. Only the recognised text is saved in your chat history.")),
  card("c12", "Voice notes", notes.length ? h("ul", { class: "plain" }, notes.map(one)) : h("p", { class: "muted" }, "No notes yet.")),
  card("c12", "Text history", rows.length ? h("ul", { class: "plain" }, rows.slice(-10).map((m) => h("li", {}, h("b", {}, m.role === "user" ? "You: " : "HALO: "), m.text))) : h("p", { class: "muted" }, "Nothing yet."))];
}
