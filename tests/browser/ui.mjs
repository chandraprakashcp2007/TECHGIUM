// End-to-end check in a real browser (Edge or Chrome, Node 22+). No packages needed.
//   node tests/browser/ui.mjs http://127.0.0.1:8765 outdir [question.wav]
// The server must be in demo mode with an empty database: the first account becomes the administrator.
import { A11Y, audio, base, check, click, errors, finish, has, outside, sleep, tab, type } from "./driver.mjs";

try {
  const t = await tab();
  await t.size(1440, 900);
  const began = Date.now();
  await t.send("Page.navigate", { url: base });
  check("opening film starts", await t.until(`!document.getElementById("intro").hidden && !!document.querySelector("#stage canvas")`));
  console.log(`     film ready after ${Date.now() - began} ms`);
  for (const [name, wait] of [["film-1", 1500], ["film-2", 3500], ["film-3", 3500], ["film-4", 4200]]) { await sleep(wait); await t.shot(name); }
  check("film ends at the sign-in form", await t.until(`document.getElementById("intro").hidden && !!document.querySelector("#panel form")`, 20000));
  await sleep(600); await t.shot("sign-in");
  check("sign-in accessibility", !(await t.run(A11Y)).length, JSON.stringify(await t.run(A11Y)));
  await t.run(click("Replay opening film")); await sleep(300);
  check("skip works", await t.run(`(document.getElementById("skip").click(), document.getElementById("intro").hidden)`));

  // register, code, enter
  await t.run(click("Create an account"));
  for (const [k, v] of Object.entries({ username: "browser.test", password: "a-long-test-phrase", phone: "9876543210" })) await t.run(type(k, v));
  await t.run(`document.querySelector("#panel form").requestSubmit()`);
  check("demo code is shown and labelled", await t.until(`/^\\d{6}$/.test(document.getElementById("demo-code")?.textContent ?? "") && document.querySelector(".demo").textContent.includes("No SMS was sent")`));
  await t.shot("code");
  await t.run(type("code", "000000")); await t.run(`document.querySelector("#panel form").requestSubmit()`);
  check("wrong code is refused", await t.until(`!document.querySelector("#panel [role=alert]").hidden`));
  await t.run(`(() => { const e = document.querySelector('#panel [name="code"]'); e.value = document.getElementById("demo-code").textContent; document.querySelector("#panel form").requestSubmit(); })()`);
  check("signed in", await t.until(`!document.body.classList.contains("outside") && document.querySelectorAll("#main .card").length > 2`));

  // every page, wide and narrow
  const pages = await t.run(`[...document.querySelectorAll("#nav a")].map((a) => a.hash.slice(1))`);
  check("all 24 pages are in the menu", pages.length === 24, String(pages.length));
  for (const [label, w, hgt] of [["wide", 1440, 900], ["phone", 390, 844]]) {
    await t.size(w, hgt);
    for (const p of pages) {
      await t.run(`location.hash = "about:blank"; document.getElementById("main").replaceChildren(); location.hash = "${p}"`);
      const ready = await t.until(`document.querySelectorAll("#main > *").length > 0 && !document.getElementById("main").textContent.startsWith("Loading")`);
      await sleep(p === "twin" || p === "overview" ? 1800 : 250);
      const bad = await t.run(A11Y), over = await t.run("document.documentElement.scrollWidth - innerWidth"), broken = await t.run(has("This page cannot be shown"));
      check(`${label} ${p}`, ready && !broken && over <= 0 && !bad.length, JSON.stringify({ ready, broken, over, bad: bad.slice(0, 6) }));
      await t.shot(`${label}-${p}`);
    }
  }
  await t.size(1440, 900);

  // digital twin scenes
  await t.run(`location.hash = "twin"`); await t.until(`!!document.querySelector(".twin-stage canvas")`);
  for (const [name, text] of [["riding", "SIMULATED"], ["charging", ""], ["ageing", ""], ["analysis", ""], ["exploded", "Current sensor"]]) {
    await t.run(`document.querySelector('[data-scene="${name}"]').click()`); await sleep(2600);
    if (text) check(`twin ${name} is labelled`, await t.run(has(text, ".twin")));
    await t.shot(`twin-${name}`);
  }
  await t.run(click("Free look")); const before = await t.run(`document.querySelector('[aria-pressed="true"][data-scene]').dataset.scene`);
  check("twin can be turned", (await t.run(click("Other side"))) && before === "exploded"); await sleep(400); await t.shot("twin-other-side");
  await t.run(`document.querySelector('[data-scene="interface"]').click()`);
  check("scene six leads into the dashboard", await t.until(`location.hash === "#overview"`, 8000));

  // a withheld prediction is withheld everywhere
  await t.send("Page.navigate", { url: `${base}/?family=F03&level=5#overview` });
  check("withheld wording", await t.until(has("Prediction withheld — insufficient reliable evidence.")));
  await t.shot("withheld");
  for (const p of ["health", "rul", "shield"]) { await t.run(`location.hash = "${p}"`); check(`withheld on ${p}`, await t.until(has("Prediction withheld — insufficient reliable evidence."))); }
  await t.run(`location.hash = "cause"`); await t.until(has("Simulated fault"));
  await t.until(click("Send to alerts")); await sleep(600);
  await t.run(`location.hash = "alerts"`);
  check("alert shows Tamil audio and origin", await t.until(`${has("Simulated fault")} && ${has("Play in Tamil")}`));
  await t.shot("alert");

  // assistant
  await t.run(`location.hash = "halo"`); await t.until(`!!document.querySelector(".ask input")`);
  await t.run(`(() => { document.querySelector(".ask input").value = "என் பேட்டரி health இப்போ எப்படி இருக்கு?"; document.querySelector(".ask").requestSubmit(); })()`);
  check("Tamil question gets a Tamil answer that abstains", await t.until(`[...document.querySelectorAll(".bubble.halo")].at(-1)?.textContent.includes("நிறுத்தி வைக்கப்பட்டுள்ளது")`));
  await t.shot("chat");
  if (audio) {
    await t.run(`document.querySelector(".ask select").value = "ta"`);
    const count = await t.run(`document.querySelectorAll(".bubble.user").length`);
    await t.run(click("Speak", ".ask")); await sleep(5500); await t.run(click("Stop", ".ask"));
    check("spoken question is understood", await t.until(`document.querySelectorAll(".bubble.halo").length > ${count}`, 40000));
    console.log("     heard:", await t.run(`[...document.querySelectorAll(".bubble.user p")].at(-1).textContent`));
    await t.shot("spoken");
    await t.run(`location.hash = "voice"`); await t.until(has("Record a voice note"));
    await t.run(click("Record a voice note", "#main")); await sleep(1500); await t.run(click("Stop recording", "#main"));
    check("voice note recorded, playable, deletable", await t.until(`${has("Play")} && ${has("Delete")}`));
    await t.run(click("Delete", "#main")); check("voice note deleted", await t.until(has("No notes yet.")));
  }

  // live mock with an injected fault
  await t.run(`location.hash = "live"`); await t.until(click("Start mock bench"));
  check("mock bench runs", await t.until(has("Signal checks pass"), 30000));
  await t.run(click("Dropout", "#main")); check("injected fault is seen", await t.until(has("Missing values"), 20000)); await t.shot("live-fault");
  await t.run(click("Stop", "#main"));

  // reduced motion and light theme
  await t.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await t.run(click("Sign out"));
  check("signed out", await t.until(`document.body.classList.contains("outside") && !!document.querySelector("#panel form")`));
  await t.run(`sessionStorage.clear()`); await t.send("Page.navigate", { url: `${base}/?theme=light` }); await sleep(1500);
  check("no film with reduced motion", await t.run(`document.getElementById("intro").hidden && !!document.querySelector("#panel form")`));
  await t.size(390, 844); await sleep(800); await t.shot("phone-sign-in");
  check("phone sign-in fits", (await t.run("document.documentElement.scrollWidth - innerWidth")) <= 0);
  check("no script or console errors", !errors.length, JSON.stringify([...new Set(errors)].slice(0, 8)));
  check("no request left this computer", !outside.size, [...outside].join(" "));
} catch (e) { check("run completed", false, e.stack); }
await finish();
