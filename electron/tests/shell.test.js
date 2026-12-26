// The desktop shell, run against a stand-in for Electron, a stand-in Python and real local ports. No network, no windows.
const test = require("node:test");
const assert = require("node:assert");
const { EventEmitter } = require("node:events");
const childProcess = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const Module = require("node:module");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");

const MAIN = path.join(__dirname, "..", "main.js");
const HEALTH = JSON.stringify({ status: "ok", mode: "fake", embedder: "hash", claims: 36 });
const posix = { skip: process.platform === "win32" && "the stand-in Python is a shell script" };
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "td-shell-"));
test.after(() => fs.rmSync(dir, { recursive: true, force: true }));

// A "Python" that behaves in one of a few ways; a working one serves /api/health on the port it's given.
function python(name, body) {
  const js = path.join(dir, `${name}.js`), sh = path.join(dir, name);
  fs.writeFileSync(js, body);
  fs.writeFileSync(sh, `#!/bin/sh\nexec "${process.execPath}" "${js}" "$@"\n`, { mode: 0o755 });
  return sh;
}
const serve = `const p = process.argv[process.argv.indexOf("--port") + 1];
require("http").createServer((q, r) => r.end(${JSON.stringify(HEALTH)})).listen(+p, "127.0.0.1");`;

const until = async (check, ms = 8000) => {
  const end = Date.now() + ms;
  while (Date.now() < end) { const v = check(); if (v) return v; await new Promise((r) => setTimeout(r, 25)); }
  throw new Error("waited too long");
};
const alive = (pid) => { try { process.kill(pid, 0); return true; } catch { return false; } };
const listen = (server) => new Promise((r) => server.listen(0, "127.0.0.1", () => r(String(server.address().port))));
const freePort = async () => { const s = net.createServer(); const p = await listen(s); await new Promise((r) => s.close(r)); return p; };

// Loads main.js afresh. Returns what it did: pages shown, links opened, dialogs, and the child processes it started.
function start(env, { platform, lock = true, answer = 0, spawn } = {}) {
  const seen = { pages: [], opened: [], dialogs: [], children: [], commands: [], quits: 0, title: "" };
  const app = Object.assign(new EventEmitter(), {
    requestSingleInstanceLock: () => lock,
    whenReady: () => Promise.resolve(),
    quit: () => {
      seen.quits++;
      const e = { stopped: false, preventDefault() { this.stopped = true; } };
      app.emit("will-quit", e);
      if (!e.stopped) seen.ended = true;
    },
  });
  class BrowserWindow extends EventEmitter {
    constructor() {
      super();
      seen.win = this;
      this.webContents = Object.assign(new EventEmitter(), { setWindowOpenHandler: (fn) => { seen.openWindow = fn; } });
    }
    async loadURL(url) { seen.pages.push(url.startsWith("data:") ? decodeURIComponent(url) : url); }
    setTitle(t) { seen.title = t; }
    isMinimized() { return false; }
    restore() {}
    focus() { seen.focused = true; }
  }
  const electron = {
    app, BrowserWindow,
    shell: { openExternal: async (url) => { seen.opened.push(url); } },
    dialog: { showMessageBox: async (...a) => { seen.dialogs.push(a.at(-1)); return { response: answer }; }, showErrorBox: () => {} },
  };
  const children = {
    ...childProcess,
    spawn: (...a) => { const c = (spawn || childProcess.spawn)(...a); seen.children.push(c); return c; },
    spawnSync: (...a) => { seen.commands.push(a); seen.children[0]?.emit("exit", 1, null); return { status: 0 }; },
  };
  const load = Module._load, saved = { ...process.env }, real = Object.getOwnPropertyDescriptor(process, "platform");
  Module._load = (id, ...rest) => (id === "electron" ? electron : /child_process$/.test(id) ? children : load(id, ...rest));
  Object.assign(process.env, env);
  if (platform) Object.defineProperty(process, "platform", { ...real, value: platform });
  delete require.cache[MAIN];
  try { require(MAIN); } finally { Module._load = load; }
  seen.app = app;
  seen.last = () => seen.pages.at(-1) || "";
  seen.end = async () => {
    if (!seen.ended) app.quit();
    seen.win?.emit("closed");
    await until(() => seen.ended);
    Object.defineProperty(process, "platform", real);
    for (const k of Object.keys(process.env)) if (!(k in saved)) delete process.env[k];
    Object.assign(process.env, saved);
  };
  return seen;
}

test("quitting stops the backend it started", posix, async () => {
  const port = await freePort();
  const s = start({ TD_PORT: port, TD_PYTHON: python("works", serve) });
  await until(() => s.last() === `http://127.0.0.1:${port}`);
  const { pid } = s.children[0];
  assert.ok(alive(pid));
  s.app.quit(); // File > Quit and Cmd+Q: no window-all-closed
  await until(() => s.ended);
  assert.ok(!alive(pid));
  await s.end();
});

test("a backend that ignores the request to stop is ended anyway", posix, async () => {
  const port = await freePort();
  const s = start({ TD_PORT: port, TD_PYTHON: python("stubborn", `process.on("SIGTERM", () => {});${serve}`) });
  await until(() => s.last() === `http://127.0.0.1:${port}`);
  s.app.quit();
  await until(() => s.ended, 9000);
  assert.ok(!alive(s.children[0].pid));
  await s.end();
});

test("on Windows the whole process tree is stopped", async () => {
  const port = await freePort();
  const child = Object.assign(new EventEmitter(), { pid: 4321, stderr: new EventEmitter(), kill() {} });
  const s = start({ TD_PORT: port, TD_PYTHON: "C:\\python.exe" }, { platform: "win32", spawn: () => child });
  await until(() => s.children.length);
  s.app.quit();
  await until(() => s.ended);
  assert.match(s.commands[0][0], /taskkill\.exe$/);
  assert.deepStrictEqual(s.commands[0][1], ["/pid", "4321", "/T", "/F"]);
  await s.end();
});

test("a missing Python is named within seconds", async () => {
  const s = start({ TD_PORT: await freePort(), TD_PYTHON: path.join(dir, "no-such-python") });
  await until(() => /Python wasn't found/.test(s.last()), 4000);
  assert.match(s.last(), /no-such-python/);
  await s.end();
});

test("a missing package is named within seconds, with the command that installs it", posix, async () => {
  const py = python("bare", `console.error("python: No module named uvicorn"); process.exit(1)`);
  const s = start({ TD_PORT: await freePort(), TD_PYTHON: py });
  await until(() => /<b>uvicorn<\/b> is missing/.test(s.last()), 4000);
  assert.match(s.last(), /-m pip install -r requirements\.txt/);
  await s.end();
});

test("another program's page is never shown, and no backend is started beside it", async () => {
  for (const reply of ["<title>Other app</title>", '{"status":"ok"}']) {
    const other = http.createServer((q, r) => r.end(reply));
    const port = await listen(other);
    const s = start({ TD_PORT: port });
    await until(() => /Another program is using port/.test(s.last()), 4000);
    assert.ok(!s.pages.includes(`http://127.0.0.1:${port}`));
    assert.strictEqual(s.children.length, 0);
    await s.end();
    other.close();
  }
});

test("a program that takes the port and never answers is reported", async () => {
  const sockets = [], other = net.createServer((c) => sockets.push(c));
  const s = start({ TD_PORT: await listen(other) });
  await until(() => /Another program is using port/.test(s.last()), 12000);
  await s.end();
  sockets.forEach((c) => c.destroy());
  other.close();
});

test("a backend that is already running is used only after asking, says so, and is left running", async () => {
  const other = http.createServer((q, r) => r.end(HEALTH));
  const port = await listen(other);
  const no = start({ TD_PORT: port }, { answer: 1 });
  await until(() => no.ended);
  assert.ok(!no.pages.includes(`http://127.0.0.1:${port}`));
  await no.end();

  const yes = start({ TD_PORT: port });
  await until(() => yes.last() === `http://127.0.0.1:${port}`);
  assert.match(yes.dialogs[0].message, /already running/);
  yes.win.emit("page-title-updated", { preventDefault() {} }, "Atlas");
  assert.match(yes.title, /^Atlas .*already running on port/);
  assert.strictEqual(yes.children.length, 0);
  await yes.end();
  assert.ok(other.listening);
  other.close();
});

test("a backend that stops while the window is open is reported", posix, async () => {
  const port = await freePort();
  const s = start({ TD_PORT: port, TD_PYTHON: python("works", serve) });
  await until(() => s.last() === `http://127.0.0.1:${port}`);
  s.children[0].kill("SIGKILL");
  await until(() => /The backend stopped/.test(s.last()));
  await s.end();
});

test("only web links open outside, and the window can't be sent elsewhere", async () => {
  const other = http.createServer((q, r) => r.end(HEALTH));
  const port = await listen(other);
  const s = start({ TD_PORT: port, TD_SPAWN_BACKEND: "0" });
  await until(() => s.last() === `http://127.0.0.1:${port}`);
  assert.strictEqual(s.dialogs.length, 0); // TD_SPAWN_BACKEND=0 already says so
  for (const url of ["https://example.org/a", "file:///etc/passwd", "ms-msdt:/id", "javascript:alert(1)", "not a link"]) {
    assert.deepStrictEqual(s.openWindow({ url }), { action: "deny" });
  }
  assert.deepStrictEqual(s.opened, ["https://example.org/a"]);
  for (const name of ["will-navigate", "will-redirect"]) {
    const go = (url) => { let stopped = false; s.win.webContents.emit(name, { preventDefault: () => { stopped = true; } }, url); return stopped; };
    assert.strictEqual(go(`http://127.0.0.1:${port}/api/export/dossiers.md`), false);
    assert.strictEqual(go("https://example.org/"), true);
    assert.strictEqual(go(`http://127.0.0.1:${port}.example.org/`), true);
    assert.strictEqual(go("file:///etc/passwd"), true);
  }
  await s.end();
  other.close();
});

test("port 80 and a port written with a leading zero are still the app's own pages", async () => {
  for (const [port, address] of [["80", "http://127.0.0.1/"], ["08123", "http://127.0.0.1:8123/"]]) {
    const s = start({ TD_PORT: port, TD_SPAWN_BACKEND: "0" });
    await until(() => s.win);
    const go = (url) => { let stopped = false; s.win.webContents.emit("will-navigate", { preventDefault: () => { stopped = true; } }, url); return stopped; };
    const got = [go(address), go("http://127.0.0.1:8124/")];
    await s.end();
    assert.deepStrictEqual(got, [false, true]);
    assert.deepStrictEqual(s.opened, ["http://127.0.0.1:8124/"]);
  }
});

test("a second copy closes at once, and the first comes forward", async () => {
  const second = start({ TD_PORT: await freePort() }, { lock: false });
  assert.ok(second.ended);
  assert.strictEqual(second.children.length, 0);
  await second.end();
  const first = start({ TD_PORT: await freePort(), TD_SPAWN_BACKEND: "0" });
  await until(() => first.win);
  first.app.emit("second-instance");
  assert.ok(first.focused);
  await first.end();
});

test("a port that isn't a number is refused in words", async () => {
  const s = start({ TD_PORT: "abc" });
  await until(() => /TD_PORT should be a number/.test(s.last()));
  assert.strictEqual(s.children.length, 0);
  await s.end();
});
