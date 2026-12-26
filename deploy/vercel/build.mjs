// Build for Vercel: the pages as static files, and /api forwarded to the HEALTHHALO server.
// Needs two environment variables in the Vercel project:
//   BACKEND_URL     https address of the server. Not a secret.
//   ORIGIN_SECRET   shown by "sudo hh frontend ..." on the server. Vercel adds it to forwarded requests.
//                   It is never written to the output and never reaches a browser.
import fs from "node:fs";

const fail = (text) => { console.error(`Build stopped: ${text}`); process.exit(1); };
let backend;
try { backend = new URL(process.env.BACKEND_URL ?? ""); } catch { fail("BACKEND_URL is missing or not an address."); }
if (backend.protocol !== "https:" || backend.username || backend.pathname !== "/" || backend.search || backend.hash) fail("BACKEND_URL must look like https://host with nothing after it.");
if ((process.env.ORIGIN_SECRET ?? "").length < 32) fail("ORIGIN_SECRET is missing or shorter than 32 characters.");
// Vercel answers every /api request with an error when a header value holds a line break or a space.
if (!/^[\x21-\x7e]+$/.test(process.env.ORIGIN_SECRET)) fail("ORIGIN_SECRET holds a space, line break or other invisible character. Enter it again.");

const out = ".vercel/output";
fs.rmSync(out, { recursive: true, force: true });
fs.cpSync("healthhalo/web", `${out}/static`, { recursive: true });

// The same rules the server sends with its own pages, see healthhalo/server.py.
const headers = {
  "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "same-origin",
  "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
  "Strict-Transport-Security": "max-age=31536000",
};
const config = { version: 3, routes: [
  // Answers are private: they must never be stored by the network in between.
  { src: "^/api/(.*)$", headers: { "x-vercel-enable-rewrite-caching": "0" }, continue: true },
  { src: "^/api/(.*)$", dest: `${backend.origin}/api/$1`, transforms: [
    { type: "request.headers", op: "set", target: { key: "x-healthhalo-origin-secret" }, args: "$ORIGIN_SECRET", env: ["ORIGIN_SECRET"] }] },
  { src: "^/vendor/.*$", headers: { ...headers, "Cache-Control": "public, max-age=86400" }, continue: true },
  { src: "^/(?!vendor/).*$", headers: { ...headers, "Cache-Control": "no-store" }, continue: true },
  { handle: "filesystem" },
] };
const text = JSON.stringify(config, null, 2);
if (text.includes(process.env.ORIGIN_SECRET)) fail("the secret would be written to the output.");
fs.writeFileSync(`${out}/config.json`, text);
console.log(`Pages built. /api goes to ${backend.origin}`);
