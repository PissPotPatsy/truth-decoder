// Starts the FastAPI backend (unless TD_SPAWN_BACKEND=0), waits for it, opens the UI, and stops the backend on quit.
const { app, BrowserWindow, dialog, shell } = require("electron");
const { spawn, spawnSync } = require("child_process");
const path = require("path");
const http = require("http");

const PORT = process.env.TD_PORT || "8765";
const URL_HERE = `http://127.0.0.1:${PORT}`;
const BACKEND_DIR = path.join(__dirname, "..", "backend");
const WINDOWS = process.platform === "win32";
const SPAWN = process.env.TD_SPAWN_BACKEND !== "0";
const STOP_MS = 5000; // how long the backend gets to finish before it is ended

let backend = null; // only ever a process this window started
let stopped = null; // why there is no backend to wait for
let tail = ""; // the backend's last messages
let win = null;
let showing = false; // the app itself is on screen
let quitting = false;

function pythonPath() {
  if (process.env.TD_PYTHON) return process.env.TD_PYTHON;
  return WINDOWS
    ? path.join(BACKEND_DIR, ".venv", "Scripts", "python.exe")
    : path.join(BACKEND_DIR, ".venv", "bin", "python");
}

function startBackend() {
  backend = spawn(pythonPath(), ["-m", "uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1", "--port", PORT],
    { cwd: BACKEND_DIR, stdio: ["ignore", "inherit", "pipe"], windowsHide: true });
  backend.stderr.on("data", (d) => { process.stderr.write(d); tail = (tail + d).slice(-3000); });
  const gone = (why) => {
    if (stopped) return;
    stopped = why;
    backend = null;
    if (showing && !quitting) showProblem();
  };
  backend.on("error", (e) => gone(e.code === "ENOENT" ? `Python wasn't found at ${pythonPath()}.` : `Python couldn't be started (${e.message}).`));
  backend.on("close", (code, signal) => gone(`The backend stopped (${signal || `exit code ${code}`}).`));
}

function stopBackend() {
  const child = backend;
  return new Promise((resolve) => {
    if (child.exitCode != null || child.signalCode != null) return resolve();
    const timers = [setTimeout(() => child.kill("SIGKILL"), STOP_MS), setTimeout(() => done(), STOP_MS + 1000)];
    const done = () => { timers.forEach(clearTimeout); resolve(); };
    child.once("exit", done);
    // On Windows python.exe in a virtual environment starts the real Python as its child, so end the whole tree.
    const taskkill = path.join(process.env.SystemRoot || "C:\\Windows", "System32", "taskkill.exe");
    if (!WINDOWS || spawnSync(taskkill, ["/pid", String(child.pid), "/T", "/F"], { windowsHide: true }).status !== 0) child.kill();
  });
}

// "ours": Truth-Decoder answers; "other": another program does; "silent": the port is taken but nothing comes back; null: port free
function probe() {
  return new Promise((resolve) => {
    const req = http.get(`${URL_HERE}/api/health`, { timeout: 2000, agent: false }, (res) => {
      let body = "";
      res.on("data", (d) => { body += d; if (body.length > 1e5) { resolve("other"); req.destroy(); } });
      res.on("end", () => {
        try {
          const j = JSON.parse(body);
          resolve(j.status === "ok" && "claims" in j && "embedder" in j ? "ours" : "other");
        } catch { resolve("other"); }
      });
    });
    req.on("timeout", () => { resolve("silent"); req.destroy(); });
    req.on("error", (e) => resolve(e.code === "ECONNREFUSED" ? null : "other"));
  });
}

const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
const load = (url) => (win ? win.loadURL(url).catch(() => {}) : null); // a load cut short by the next one isn't an error
const page = (title, html) => load("data:text/html;charset=utf-8," + encodeURIComponent(
  `<!doctype html><html lang="en"><title>Truth-Decoder</title><body style="font:15px system-ui;padding:32px;max-width:46rem;background:#E4EAE7;color:#17232A">
   <h1 style="font-size:1.5em">${title}</h1>${html}</body></html>`));
const messages = () => (tail ? `<p>The backend's last messages:</p><pre style="white-space:pre-wrap">${esc(tail)}</pre>` : "");

function advice() {
  const python = process.env.TD_PYTHON || (WINDOWS ? ".\\.venv\\Scripts\\python" : ".venv/bin/python");
  const missing = (tail.match(/No module named '?([\w.]+)/) || [])[1];
  if (/^Python/.test(stopped)) {
    return process.env.TD_PYTHON ? "Check the path in <code>TD_PYTHON</code>."
      : "Create the virtual environment in <code>backend/.venv</code> (see Quick start in the README), or set <code>TD_PYTHON</code> to the Python you use.";
  }
  if (missing) {
    return `The Python package <b>${esc(missing)}</b> is missing. In the <code>backend</code> folder, run
      <code>${esc(python)} -m pip install -r requirements.txt</code>, then start the app again.`;
  }
  if (/address already in use|10048/i.test(tail)) return `Another program is using port ${PORT}. Close it, or set <code>TD_PORT</code> to another number.`;
  if (/10013/.test(tail)) return `Windows doesn't allow programs to use port ${PORT}. Set <code>TD_PORT</code> to another number, such as 8865.`;
  return tail ? "Close this window and start the app again." : "";
}

function showProblem() {
  showing = false;
  return page("The backend isn't running", `<p>${esc(stopped)}</p><p>${advice()}</p>${messages()}`);
}

const isWeb = (url) => { try { return /^https?:$/.test(new URL(url).protocol); } catch { return false; } };
const isApp = (url) => { try { return new URL(url).origin === new URL(URL_HERE).origin; } catch { return false; } };
const openOutside = (url) => { if (isWeb(url)) shell.openExternal(url).catch(() => {}); };

function openWindow() {
  win = new BrowserWindow({
    width: 1320, height: 860, backgroundColor: "#E4EAE7", title: "Truth-Decoder",
    webPreferences: { contextIsolation: true, nodeIntegration: false },
  });
  win.on("closed", () => { win = null; });
  win.webContents.setWindowOpenHandler(({ url }) => { openOutside(url); return { action: "deny" }; });
  // The window stays on the app; web links open in the browser, and anything else is dropped.
  const stay = (e, url) => { if (!isApp(url)) { e.preventDefault(); openOutside(url); } };
  win.webContents.on("will-navigate", stay);
  win.webContents.on("will-redirect", stay);
}

// A backend that was already there may be older code or another database, so using it is the person's choice and stays visible.
async function agreeToShare() {
  const { response } = await dialog.showMessageBox(win, {
    type: "question", buttons: ["Use it", "Close"], defaultId: 0, cancelId: 1, title: "Truth-Decoder",
    message: `Truth-Decoder is already running on port ${PORT}`,
    detail: "It was started somewhere else, such as a terminal, or was left behind when the app was cut off. This window can use it, " +
      "but it may be an older version, and closing this window won't stop it. To start fresh, close this window and end that one first.",
  });
  if (response !== 0) return false;
  win?.on("page-title-updated", (e, title) => { e.preventDefault(); win.setTitle(`${title} (already running on port ${PORT})`); });
  return true;
}

async function open() {
  openWindow();
  if (!/^\d{1,5}$/.test(PORT) || +PORT < 1 || +PORT > 65535) {
    stopped = `TD_PORT should be a number from 1 to 65535, not "${PORT}".`;
    return showProblem();
  }
  await page("Starting…", SPAWN ? "<p>The first start sets up the archive and can take a little longer.</p>"
    : `<p>Waiting for the backend on port ${PORT}. <code>TD_SPAWN_BACKEND=0</code> is set, so start it yourself.</p>`);

  let state = await probe();
  for (let i = 0; i < 3 && state === "silent"; i++) state = await probe(); // a busy Truth-Decoder gets a few seconds
  if (state === "ours" && SPAWN && win && !(await agreeToShare())) return app.quit();
  if (state === "other" || state === "silent") stopped = `Another program is using port ${PORT}. Close it, or set TD_PORT to another number.`;
  if (state === null && SPAWN && !quitting) startBackend();

  for (let i = 1; state !== "ours" && !stopped && win; i++) {
    await pause(500);
    state = await probe();
    if (i === 240 && SPAWN && !stopped) page("Still starting…", `<p>This is taking longer than usual.</p>${messages()}`);
  }
  if (!win || quitting) return;
  if (stopped) return showProblem();
  showing = true;
  await load(URL_HERE);
}

process.stderr.on("error", () => {}); // the terminal it was started from may be gone
if (!app.requestSingleInstanceLock()) {
  console.log("Truth-Decoder is already open.");
  app.quit();
} else {
  app.on("second-instance", () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });
  app.whenReady().then(open);
}

app.on("window-all-closed", () => app.quit());
// Every way of quitting ends here (closing the window, File > Quit, Cmd+Q), so this is where the backend is stopped.
app.on("will-quit", (e) => {
  quitting = true;
  if (!backend) return;
  e.preventDefault();
  stopBackend().then(() => { backend = null; app.quit(); });
});
