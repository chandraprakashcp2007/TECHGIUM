// A small stand-in for Vercel, for tests: serves .vercel/output and follows the route rules used in
// deploy/vercel/build.mjs. It is not Vercel. The real site must be checked after deployment.
//   ORIGIN_SECRET=... node scripts/vercel_local.mjs 3000
import fs from "node:fs";
import http from "node:http";
import https from "node:https";
import path from "node:path";

const root = path.resolve(".vercel/output/static");
const { routes } = JSON.parse(fs.readFileSync(".vercel/output/config.json", "utf8"));
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".txt": "text/plain" };

http.createServer((req, res) => {
  const url = new URL(req.url, "http://x");
  let extra = {};
  for (const r of routes) {
    if (r.handle === "filesystem") {
      const file = path.join(root, url.pathname.endsWith("/") ? `${url.pathname}index.html` : url.pathname);
      if (file.startsWith(root) && fs.existsSync(file) && fs.statSync(file).isFile()) {
        res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] ?? "application/octet-stream", ...extra });
        fs.createReadStream(file).pipe(res);
        return;
      }
      continue;
    }
    const match = url.pathname.match(new RegExp(r.src));
    if (!match) continue;
    extra = { ...extra, ...r.headers };
    if (!r.dest) continue;
    const to = new URL(r.dest.replace(/\$(\d)/g, (_, k) => match[k]) + url.search);
    // Like Vercel: the visitor's address is set by the network, never taken from the visitor.
    const headers = { ...req.headers, host: to.host, "x-real-ip": req.socket.remoteAddress, "x-forwarded-for": req.socket.remoteAddress, "x-forwarded-host": req.headers.host };
    for (const t of r.transforms ?? []) headers[t.target.key] = t.args.replace(/\$(\w+)/g, (_, k) => process.env[k]);
    if (process.env.CHUNKED && headers["content-length"]) { delete headers["content-length"]; headers["transfer-encoding"] = "chunked"; }
    const out = (to.protocol === "https:" ? https : http).request(to, { method: req.method, headers }, (back) => { res.writeHead(back.statusCode, { ...back.headers, ...extra }); back.pipe(res); });
    out.on("error", (e) => { res.writeHead(502).end(e.code); });
    req.pipe(out);
    return;
  }
  res.writeHead(404, extra).end("Not found");
}).listen(Number(process.argv[2] ?? 3000), "127.0.0.1", () => console.log("stand-in ready"));
