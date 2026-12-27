// The pages on one site, the server on another: sign-in by authenticator app, dashboard, refresh.
//   INVITE=... node tests/browser/frontend.mjs https://name.vercel.app outdir
// Creates one ordinary account called browser-<time>. It prints no secret.
import crypto from "node:crypto";
import { A11Y, base, check, click, errors, finish, outside, sleep, tab, type } from "./driver.mjs";

const totp = (secret, step) => {
  const bits = [...secret].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const time = Buffer.alloc(8); time.writeBigUInt64BE(BigInt(step));
  const d = crypto.createHmac("sha1", Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)))).update(time).digest();
  return String((d.readUInt32BE(d[19] & 15) & 0x7fffffff) % 1e6).padStart(6, "0");
};
const step = () => Math.floor(Date.now() / 30000);
const me = { username: `browser-${Date.now()}`, password: crypto.randomBytes(12).toString("hex") };

try {
  const t = await tab(); await t.size(1280, 900);
  await t.send("Page.navigate", { url: `${base}/?nointro` });
  check("sign-in page", await t.until(`document.querySelector('#panel [name="username"]')`, 30000));
  await t.run(click("Create an account")); await t.until(`document.querySelector('#panel [name="invite"]')`);
  for (const [k, v] of Object.entries({ ...me, invite: process.env.INVITE })) await t.run(type(k, v));
  await t.run(click("Create account", "#panel"));
  check("app setup shown", await t.until(`document.getElementById("app-secret")`));
  const secret = (await t.run(`document.getElementById("app-secret").textContent`)).replaceAll(" ", "");
  let used = step();
  await t.run(type("code", totp(secret, used))); await t.run(click("Sign in", "#panel"));
  const inside = `!document.body.classList.contains("outside") && document.querySelectorAll("#main .card").length > 2`;
  check("signed in, dashboard shows cards", await t.until(inside, 30000));
  await t.shot("frontend-dashboard");
  check("the session cookie is hidden from scripts", (await t.run("document.cookie")) === "");
  for (const page of ["health", "alerts", "profile"]) {
    await t.run(`location.hash = "${page}"`); await sleep(1200);
    check(`page ${page}`, await t.run(`document.querySelectorAll("#main .card").length > 0 && !document.querySelector("#main .banner.stop[role=alert]")`));
  }
  await t.send("Page.reload"); await sleep(1000);
  check("still signed in on the same page after a refresh", await t.until(inside.replace("> 2", "> 0") + ` && location.hash === "#profile"`, 30000));
  const problems = await t.run(A11Y); check("accessible", !problems.length, problems.join("; "));
  await t.run(`document.getElementById("logout").click()`);
  check("signed out", await t.until(`document.querySelector('#panel [name="username"]')`));
  check("data is closed after sign-out", (await t.run(`fetch("/api/cells").then((r) => r.status)`)) === 401);
  for (const [k, v] of Object.entries(me)) await t.run(type(k, v));
  await t.run(click("Continue", "#panel")); await t.until(`document.querySelector('#panel [name="code"]')`);
  while (step() <= used) await sleep(500); // each code works once
  await t.run(type("code", totp(secret, step()))); await t.run(click("Sign in", "#panel"));
  check("second sign-in", await t.until(inside, 30000));
  check("no script or console errors", !errors.length, errors.join("; "));
  check("no request went to another site", !outside.size, [...outside].join(" "));
} catch (e) { check("run completed", false, e.stack); }
await finish();
