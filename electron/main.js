// Starts the FastAPI backend (unless TD_SPAWN_BACKEND=0), waits for it, then opens the UI.
const { app, BrowserWindow, dialog, shell } = require("electron");
const { spawn } = require("child_process");
const path = require("path");
const http = require("http");

const PORT = process.env.TD_PORT || "8765";
const URL = `http://127.0.0.1:${PORT}`;
const BACKEND_DIR = path.join(__dirname, "..", "backend");
let backend = null;

function pythonPath() {
  if (process.env.TD_PYTHON) return process.env.TD_PYTHON;
  return process.platform === "win32"
    ? path.join(BACKEND_DIR, ".venv", "Scripts", "python.exe")
    : path.join(BACKEND_DIR, ".venv", "bin", "python");
}

function startBackend() {
  if (process.env.TD_SPAWN_BACKEND === "0") return;
  backend = spawn(pythonPath(), ["-m", "uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1", "--port", PORT], {
    cwd: BACKEND_DIR,
    stdio: "inherit",
    windowsHide: true,
  });
  backend.on("error", (err) => {
    dialog.showErrorBox("The backend didn't start",
      `${err.message}\n\nCreate the virtual environment in backend/.venv (see README), or set TD_PYTHON to your Python path. ` +
      "To run the backend yourself, set TD_SPAWN_BACKEND=0.");
  });
}

function waitForHealth(tries = 80) {
  return new Promise((resolve, reject) => {
    const attempt = (left) => {
      http.get(`${URL}/api/health`, (res) => {
        res.resume();
        res.statusCode === 200 ? resolve() : retry(left);
      }).on("error", () => retry(left));
    };
    const retry = (left) => (left <= 0 ? reject(new Error("No response from the backend")) : setTimeout(() => attempt(left - 1), 500));
    attempt(tries);
  });
}

app.whenReady().then(async () => {
  startBackend();
  const win = new BrowserWindow({
    width: 1320, height: 860, backgroundColor: "#E4EAE7", title: "Truth-Decoder",
    webPreferences: { contextIsolation: true, nodeIntegration: false },
  });
  win.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: "deny" }; });
  try {
    await waitForHealth();
    await win.loadURL(URL);
  } catch (err) {
    await win.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(
      `<body style="font:15px system-ui;padding:32px;background:#E4EAE7;color:#17232A">
       <h2>The backend isn't responding on port ${PORT}</h2>
       <p>Check the terminal for errors. From backend/, you can start it by hand with:</p>
       <pre>uvicorn app.main:create_app --factory --port ${PORT}</pre></body>`));
  }
});

app.on("window-all-closed", () => {
  if (backend) backend.kill();
  app.quit();
});
