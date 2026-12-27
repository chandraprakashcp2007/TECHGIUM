// Sign-up as a visitor does it: no invitation, no app, a DEMO OTP on the page. Then recovery and refresh.
//   node tests/browser/demo_otp.mjs http://127.0.0.1:8765 outdir
// The server must run in production mode with HEALTHHALO_DEMO_OTP=1. Opens one ordinary account.
import { A11Y, base, check, click, errors, finish, outside, sleep, tab, type } from "./driver.mjs";

const me = { username: `visitor-${Date.now() % 1e9}`, password: `phrase-${Date.now()}-x`, phone: `9${String(Date.now()).slice(-9)}` };
const text = (id) => `document.getElementById("${id}")?.textContent`;
const inside = `!document.body.classList.contains("outside") && document.querySelectorAll("#main .card").length > 0`;

try {
  const t = await tab(); await t.size(1280, 900);
  const fill = async (values) => { for (const [k, v] of Object.entries(values)) await t.run(type(k, v)); };
  await t.send("Page.navigate", { url: `${base}/?nointro` });
  check("sign-in page", await t.until(`document.querySelector('#panel [name="username"]')`, 60000));
  check("the page says that sign-in is a demo", await t.run(`!document.getElementById("demo-note").hidden && document.getElementById("demo-note").textContent.includes("no SMS")`));
  await t.run(click("Create an account")); await t.until(`document.querySelector('#panel [name="invite"]')`);
  check("the invitation is optional", await t.run(`!document.querySelector('[name="invite"]').required && document.querySelector('[name="phone"]').required`));
  await fill(me); await t.run(click("Create account", "#panel"));
  check("DEMO OTP shown, no app setup", await t.until(`/^\\d{6}$/.test(${text("demo-code")} ?? "")`, 30000) && await t.run(`document.querySelector(".demo").textContent.includes("DEMO OTP") && document.querySelector(".demo").textContent.includes("No SMS was sent") && !document.getElementById("app-secret")`));
  const first = await t.run(text("demo-code"));
  check("accessible", !(await t.run(A11Y)).length, (await t.run(A11Y)).join("; "));
  await t.size(390, 844); check("fits a phone", (await t.run("document.documentElement.scrollWidth - innerWidth")) <= 0); await t.shot("demo-otp-phone"); await t.size(1280, 900);
  await t.run(type("code", first === "000000" ? "111111" : "000000")); await t.run(click("Verify", "#panel"));
  check("a wrong code is refused", await t.until(`!document.querySelector("#panel .banner.stop").hidden`));
  check("a new code can be asked for after the wait", await t.until(`!!([...document.querySelectorAll("#panel button")].find((b) => b.textContent === "Send a new code" && !b.disabled))`, 40000));
  await t.run(click("Send a new code")); check("the new code is different", await t.until(`${text("demo-code")} !== "${first}"`, 15000));
  await t.run(type("code", await t.run(text("demo-code")))); await t.run(click("Verify", "#panel"));
  check("recovery key shown once", await t.until(`(${text("recovery-key")} ?? "").length === 35`, 30000)); await t.shot("demo-otp-key");
  const key = await t.run(text("recovery-key"));
  await t.run(click("I have saved it")); check("dashboard opens", await t.until(inside, 30000));
  await t.run(`location.hash = "profile"`); await t.until(`document.getElementById("main").textContent.includes("Authenticator app")`);
  check("the phone is not called verified", await t.run(`document.getElementById("main").textContent.includes("Not verified")`)); await t.shot("demo-otp-profile");
  await t.send("Page.reload"); await sleep(1000); check("still signed in after a refresh", await t.until(inside, 60000));
  await t.run(`document.getElementById("logout").click()`); await t.until(`document.querySelector('#panel [name="username"]')`);
  await t.run(click("Forgot password")); check("recovery asks for the key", await t.until(`document.querySelector('[name="recovery_key"]')`));
  await fill({ username: me.username, recovery_key: key, password: `${me.password}-new` }); await t.run(click("Reset", "#panel"));
  check("a new recovery key replaces the used one", await t.until(`${text("recovery-key")} && ${text("recovery-key")} !== "${key}"`, 30000));
  await t.run(click("I have saved it")); await t.until(`document.querySelector('#panel h2')?.textContent === "Sign in"`);
  await fill({ username: me.username, password: `${me.password}-new`, phone: me.phone }); await sleep(31000); // one code each 30 seconds
  await t.run(click("Continue", "#panel")); await t.until(`/^\\d{6}$/.test(${text("demo-code")} ?? "")`, 30000);
  await t.run(type("code", await t.run(text("demo-code")))); await t.run(click("Sign in", "#panel"));
  check("sign-in with the new password", await t.until(inside, 30000));
  check("no script or console errors", !errors.length, errors.join("; "));
  check("no request went to another site", !outside.size, [...outside].join(" "));
} catch (e) { check("run completed", false, e.stack); }
await finish();
