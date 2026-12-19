// Runs tests/reader-e2e.html in a real headless Chrome and exits non-zero
// unless all five journeys pass. The *_browser.mjs contracts run the page
// scripts in node:vm against DOM stubs; this is the one check that loads the
// actual pages, so layout-dependent focus, iframe navigation, storage and
// fetch behave as they do for a reader.
//
//   node tests/run_reader_e2e.mjs            (CHROME=/path/to/chrome to override)
//
// No dependencies: Chrome is driven over the DevTools protocol with the
// WebSocket client built into Node 22.
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const TIMEOUT_MS = 180_000;
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".jsonl": "text/plain", ".xml": "application/xml", ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp" };

function chromePath() {
  const candidates = [process.env.CHROME, "google-chrome", "google-chrome-stable", "chromium", "chromium-browser"];
  for (const candidate of candidates.filter(Boolean)) {
    if (candidate.includes("/")) { if (fs.existsSync(candidate)) return candidate; continue; }
    for (const dir of (process.env.PATH || "").split(path.delimiter)) {
      const full = path.join(dir, candidate);
      if (fs.existsSync(full)) return full;
    }
  }
  throw new Error("No Chrome/Chromium found; set CHROME");
}

// A static server bound to loopback only, rooted at the checkout: the
// journeys refuse to run anywhere but localhost.
const server = http.createServer((req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  const file = path.normalize(path.join(ROOT, decodeURIComponent(url.pathname)));
  if (!file.startsWith(ROOT + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
    res.writeHead(404); res.end(); return;
  }
  res.writeHead(200, { "Content-Length": fs.statSync(file).size, "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
  fs.createReadStream(file).pipe(res);
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
const port = server.address().port;

const profile = fs.mkdtempSync(path.join(os.tmpdir(), "darkwatch-e2e-"));
const chrome = spawn(chromePath(), [
  "--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  `--user-data-dir=${profile}`, "--remote-debugging-port=0", "about:blank",
], { stdio: ["ignore", "ignore", "ignore"], detached: true });

async function cleanup() {
  // Wait for Chrome to exit before removing its profile: it keeps writing
  // there for a moment after the signal, and rmSync then fails ENOTEMPTY.
  const exited = chrome.exitCode !== null ? Promise.resolve()
    : new Promise(resolve => chrome.once("exit", resolve));
  // Its own process group (detached), so the renderer and helper processes
  // go too; killing only the browser left them writing into the profile.
  try { process.kill(-chrome.pid, "SIGKILL"); } catch { chrome.kill("SIGKILL"); }
  await Promise.race([exited, new Promise(r => setTimeout(r, 5000))]);
  server.close();
  try {
    fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  } catch (error) {
    console.error(`could not remove ${profile}: ${error.message}`);  // never the result
  }
}

async function devtoolsPort() {
  const file = path.join(profile, "DevToolsActivePort");
  const deadline = Date.now() + 30_000;
  while (Date.now() < deadline) {
    if (fs.existsSync(file)) {
      const [p] = fs.readFileSync(file, "utf8").split("\n");
      if (p) return Number(p);
    }
    await new Promise(r => setTimeout(r, 100));
  }
  throw new Error("Chrome did not open a DevTools port");
}

let exitCode = 1;
try {
  const debugPort = await devtoolsPort();
  const targets = await (await fetch(`http://127.0.0.1:${debugPort}/json/list`)).json();
  const page = targets.find(t => t.type === "page");
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  let nextId = 0;
  const pending = new Map();
  const failedRequests = [];
  socket.onmessage = event => {
    const message = JSON.parse(event.data);
    if (message.method === "Network.loadingFailed" && message.params.type === "Fetch") {
      failedRequests.push(message.params.errorText);
    }
    if (pending.has(message.id)) { pending.get(message.id)(message); pending.delete(message.id); }
  };
  const send = (method, params = {}) => new Promise(resolve => {
    const id = ++nextId;
    pending.set(id, resolve);
    socket.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async expression =>
    (await send("Runtime.evaluate", { expression, returnByValue: true })).result?.result?.value;

  await send("Network.enable");
  await send("Page.navigate", { url: `http://127.0.0.1:${port}/tests/reader-e2e.html?autorun=1` });
  const deadline = Date.now() + TIMEOUT_MS;
  let result = "";
  while (Date.now() < deadline && !result) {
    await new Promise(r => setTimeout(r, 500));
    result = await evaluate("document.body && document.body.dataset.result || ''");
  }
  const log = await evaluate("document.getElementById('results') && document.getElementById('results').textContent");
  console.log((log || "").trim());
  if (result === "pass") {
    console.log("reader end-to-end journeys passed in headless Chrome");
    exitCode = 0;
  } else {
    if (failedRequests.length) console.error("Fetch errors:", failedRequests.join(", "));
    console.error(result ? "reader end-to-end journeys failed" : `reader end-to-end journeys timed out after ${TIMEOUT_MS / 1000}s`);
  }
  socket.close();
} catch (error) {
  console.error(error.message);
} finally {
  await cleanup();
}
process.exit(exitCode);
