// Opening film, sign-in, registration, one-time codes and password recovery.
import { $, api, h, state } from "./kit.js";
import * as sound from "./sound.js";

export const calm = () => localStorage.getItem("hh-motion") === "off" || matchMedia("(prefers-reduced-motion: reduce)").matches;
let stage = null;
const CAPTIONS = [[0.3, "Electrical startup"], [2.0, "Machine present"], [3.7, "Headlight on"], [4.8, "Battery awake"], [6.0, "Energy to motor and wheel"], [7.6, "Moving"], [10.2, ""]];

async function openStage() {
  if (stage) return stage;
  try {
    const { createStage } = await import("./bike.js");
    stage = createStage($("stage"), { still: calm() });
  } catch { $("stage").classList.add("flat"); } // no WebGL: the page works without the picture
  return stage;
}
export function closeStage() { stage?.dispose(); stage = null; }

export async function playIntro(after) {
  const intro = $("intro");
  sessionStorage.setItem("hh-intro", "seen");
  const s = await openStage();
  if (!s || calm()) { intro.hidden = true; document.body.classList.remove("filming"); after?.(); return; }
  document.body.classList.add("filming");
  intro.hidden = false; $("mark").classList.remove("on"); sound.start();
  const end = () => { document.body.classList.remove("filming"); intro.hidden = true; sound.stop(); after?.(); };
  $("skip").onclick = () => { s.skip(); end(); };
  $("sound").onclick = () => { sound.setEnabled(!sound.enabled()); sound.start(); label(); };
  const label = () => { $("sound").textContent = sound.enabled() ? "Sound on" : "Sound off"; $("sound").setAttribute("aria-pressed", String(sound.enabled())); };
  label(); $("skip").focus();
  s.intro((t) => {
    $("caption").textContent = CAPTIONS.findLast((c) => t >= c[0])?.[1] ?? "";
    $("mark").classList.toggle("on", t > 10.4);
    sound.drive(Math.min(1, Math.max(0, (t - 4.7) / 1.5)), s.speed());
  }, end);
}

// --- forms ----------------------------------------------------------------------------------
export const COUNTRIES = [["+91", "India"], ["+65", "Singapore"], ["+971", "UAE"], ["+44", "United Kingdom"], ["+1", "United States, Canada"], ["+94", "Sri Lanka"], ["+60", "Malaysia"]];
const field = (label, attrs, hint) => h("label", { class: "field" }, label, h("input", { required: "", ...attrs }), hint ? h("small", {}, hint) : null);
const phoneFields = (optional) => h("div", { class: "phone" },
  h("label", { class: "field" }, "Country code", h("select", { name: "country", autocomplete: "tel-country-code" }, COUNTRIES.map(([c, n]) => h("option", { value: c }, `${c} ${n}`)))),
  field("Phone number", { name: "phone", inputmode: "numeric", autocomplete: "tel-national", maxlength: "15", required: optional ? null : "" }, optional ? "Leave empty if your account uses an authenticator app" : null));

function form(title, lead, fields, action, send, links) {
  const error = h("p", { class: "banner stop", role: "alert", hidden: "" });
  const button = h("button", { type: "submit" }, action);
  const el = h("form", { class: "stack", onsubmit: async (e) => {
    e.preventDefault(); error.hidden = true; button.disabled = true;
    try { await send(Object.fromEntries(new FormData(el))); } catch (x) { error.textContent = x.message; error.hidden = false; } finally { button.disabled = false; }
  } }, h("h2", {}, title), lead ? h("p", { class: "muted" }, lead) : null, ...fields, error, button,
    h("div", { class: "links" }, links.map(([text, go]) => h("button", { type: "button", class: "text", onclick: go }, text))));
  $("panel").replaceChildren(el);
  el.querySelector("input")?.focus();
  return el;
}
let entered;
const login = () => form("Sign in", null, [
  field("Username", { name: "username", autocomplete: "username", maxlength: "32" }),
  field("Password", { name: "password", type: "password", autocomplete: "current-password" }), state.app ? null : phoneFields(state.mode !== "demo")].filter(Boolean),
  state.app || state.demoOtp ? "Continue" : "Send code", async (d) => code(await api("/api/auth/login", d), "Sign in"),
  [["Create an account", register], ["Forgot password", recover]]);
const register = () => form("Create an account", null, [
  field("Username", { name: "username", autocomplete: "username", maxlength: "32" }, "3 to 32 letters, numbers, dots or dashes"),
  field("Password", { name: "password", type: "password", autocomplete: "new-password", minlength: "10" }, "At least 10 characters"), state.app ? null : phoneFields(),
  state.invite ? field("Invitation code (optional)", { name: "invite", autocomplete: "off", maxlength: "200", required: null }, "Leave empty if you have none") : null].filter(Boolean),
  "Create account", async (d) => code(await api("/api/auth/register", d), "Verify"), [["I have an account", login]]);
const recover = () => state.app || state.demoOtp ? recoverWithKey() : form("Reset password", "We send a code to the phone number on the account.", [
  field("Username", { name: "username", autocomplete: "username" }), phoneFields()],
  "Send code", async (d) => code(await api("/api/auth/recover", d), "Reset", true), [["I have a recovery key", recoverWithKey], ["Back to sign in", login]]);

const recoverWithKey = () => form("Recover your account", "Use the recovery key you saved when you opened the account or set up the app. It works once.", [
  field("Username", { name: "username", autocomplete: "username" }),
  field("Recovery key", { name: "recovery_key", autocomplete: "off", spellcheck: "false" }),
  field("New password", { name: "password", type: "password", autocomplete: "new-password", minlength: "10" }, "At least 10 characters")],
  "Reset", async (d) => { const r = await api("/api/auth/recovery-key", d); if (r.recovery_key) saveKey(r.recovery_key, login); else login(); }, [["Back to sign in", login]]);

// The key is shown once. The person confirms before the page moves on.
function saveKey(key, next) {
  form("Save your recovery key", "It resets a forgotten password. It works once and is shown only now.", [
    h("div", { class: "demo" }, h("output", { id: "recovery-key" }, key))], "I have saved it", async () => next(), []);
}

function appCode(sent) {
  const s = sent.setup;
  const steps = s ? h("div", { class: "demo" },
    h("p", {}, "1. Add this key to an authenticator app (type: time-based). On this phone, ", h("a", { href: s.link }, "open the app"), "."),
    h("output", { id: "app-secret" }, s.secret.match(/.{4}/g).join(" ")),
    h("p", {}, "2. Save this recovery key somewhere safe. It is shown only now."),
    h("output", { id: "recovery-key" }, s.recovery_key)) : null;
  form(s ? "Set up your app" : "Enter the code", s ? "Signing in needs your password and a code from an app on your phone." : "Open your authenticator app.", [steps,
    field("6-digit code from the app", { name: "code", inputmode: "numeric", autocomplete: "one-time-code", pattern: "[0-9]{6}", maxlength: "6", class: "otp" })].filter(Boolean),
    "Sign in", async (d) => { state.user = await api("/api/auth/verify", { challenge: sent.challenge, code: d.code }); entered(); }, [["Back to sign in", login]]);
}

function code(sent, action, reset = false) {
  if (sent.method === "app") { appCode(sent); return; }
  let challenge = sent.challenge;
  const demo = h("div", { class: "demo" });
  const show = (x) => demo.replaceChildren(...(x.demo_code
    ? [h("b", {}, "DEMO OTP: "), h("output", { id: "demo-code" }, x.demo_code), h("p", {}, "For demonstration only. No SMS was sent, and this does not prove that the number is yours. It works once, for 5 minutes.")]
    : state.mode === "demo" ? [h("p", {}, "If the details match an account, a DEMO code is shown here. None matched.")] : []));
  show(sent);
  const again = h("button", { type: "button", class: "text" }, "Send a new code");
  const wait = (seconds) => { again.disabled = true; const end = Date.now() + seconds * 1000;
    const timer = setInterval(() => { const left = Math.ceil((end - Date.now()) / 1000); again.textContent = left > 0 ? `Send a new code in ${left} s` : "Send a new code"; if (left <= 0) { again.disabled = false; clearInterval(timer); } }, 500); };
  const el = form("Enter the code", state.mode === "demo" || state.demoOtp ? null : `Sent to the number ending in ${sent.phone_hint}.`, [demo,
    field("6-digit code", { name: "code", inputmode: "numeric", autocomplete: "one-time-code", pattern: "[0-9]{6}", maxlength: "6", class: "otp" }),
    reset ? field("New password", { name: "password", type: "password", autocomplete: "new-password", minlength: "10" }, "At least 10 characters") : null].filter(Boolean),
    action, async (d) => {
      if (reset) { await api("/api/auth/reset", { challenge, ...d }); login(); return; }
      state.user = await api("/api/auth/verify", { challenge, code: d.code });
      if (state.user.recovery_key) { saveKey(state.user.recovery_key, entered); delete state.user.recovery_key; } else entered();
    }, [["Back to sign in", login]]);
  el.querySelector(".links").prepend(again);
  wait(sent.resend_in ?? 30);
  again.onclick = async () => { try { const x = await api("/api/auth/resend", { challenge }); challenge = x.challenge; show(x); wait(x.resend_in ?? 30); } catch (e) { demo.replaceChildren(h("p", { role: "alert" }, e.message)); wait(10); } };
}

export async function gate(onEnter) {
  entered = () => { document.body.classList.remove("outside", "filming"); closeStage(); onEnter(); };
  document.body.classList.add("outside");
  $("demo-note").hidden = state.mode !== "demo" && !state.demoOtp;
  if (state.demoOtp) $("demo-note").textContent = "Demo sign-in. Codes are shown on the page; no SMS is sent.";
  login();
  $("replay").onclick = () => playIntro(() => $("panel").querySelector("input")?.focus());
  const skip = new URLSearchParams(location.search).has("nointro") || sessionStorage.getItem("hh-intro");
  if (skip) { $("intro").hidden = true; await openStage(); } else await playIntro(() => $("panel").querySelector("input")?.focus());
}
