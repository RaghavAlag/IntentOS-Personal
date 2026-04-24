/**
 * IntentOS — Electron Main Process
 * Manages app lifecycle, BrowserWindow creation, and Python backend spawning.
 */

const { app, BrowserWindow, ipcMain, shell, Menu, Tray, nativeImage } = require('electron');
const path = require('path');
const { spawn } = require('child_process');
const isDev = require('electron-is-dev');
const fs = require('fs');

// ─── State ─────────────────────────────────────────────────────────────────
let mainWindow = null;
let tray = null;
let pythonProcess = null;
const BACKEND_PORT = process.env.FLASK_PORT || 5000;
const BACKEND_URL = `http://127.0.0.1:${BACKEND_PORT}`;

// ─── Python Backend ─────────────────────────────────────────────────────────

/**
 * Resolve the path to the Python backend entry point.
 * In production, the backend is bundled as an extraResource.
 */
function getBackendPath() {
  if (isDev) {
    return path.join(__dirname, '..', 'backend', 'app.py');
  }
  return path.join(process.resourcesPath, 'backend', 'app.py');
}

/**
 * Resolve the Python executable path.
 * In production, we use a bundled Python or system Python.
 */
function getPythonPath() {
  if (isDev) {
    const venvPaths = [
      path.join(__dirname, '..', 'backend', 'venv', 'Scripts', 'python.exe'),
      path.join(__dirname, '..', 'backend', 'venv', 'bin', 'python'),
    ];
    for (const p of venvPaths) {
      if (fs.existsSync(p)) return p;
    }
    return 'python';
  }
  return path.join(process.resourcesPath, 'python', 'python.exe');
}

function startPythonBackend() {
  const pythonPath = getPythonPath();
  const backendPath = getBackendPath();

  console.log(`[IntentOS] Starting Python backend: ${pythonPath} ${backendPath}`);

  pythonProcess = spawn(pythonPath, [backendPath], {
    env: {
      ...process.env,
      FLASK_HOST: '127.0.0.1',
      FLASK_PORT: String(BACKEND_PORT),
    },
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  pythonProcess.stdout.on('data', (data) => {
    console.log(`[Backend] ${data.toString().trim()}`);
  });

  pythonProcess.stderr.on('data', (data) => {
    console.error(`[Backend ERR] ${data.toString().trim()}`);
  });

  pythonProcess.on('close', (code) => {
    console.log(`[IntentOS] Python backend exited with code: ${code}`);
    pythonProcess = null;
  });

  pythonProcess.on('error', (err) => {
    console.error('[IntentOS] Failed to start Python backend:', err);
  });
}

function stopPythonBackend() {
  if (pythonProcess) {
    console.log('[IntentOS] Stopping Python backend...');
    pythonProcess.kill('SIGTERM');
    pythonProcess = null;
  }
}

// ─── Window ─────────────────────────────────────────────────────────────────

function createWindow() {
  const iconPath = path.join(__dirname, '..', 'assets', 'icon.png');

  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 900,
    minHeight: 600,
    frame: false,           // Custom titlebar
    transparent: false,
    backgroundColor: '#0a0a0f',
    icon: fs.existsSync(iconPath) ? iconPath : undefined,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      webSecurity: !isDev,
    },
    show: false,            // Show after ready-to-show
    titleBarStyle: 'hidden',
  });

  // Load the React app
  const startUrl = isDev
    ? 'http://localhost:3000'
    : `file://${path.join(__dirname, '..', 'build', 'index.html')}`;

  mainWindow.loadURL(startUrl);

  // Gracefully show the window
  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
    if (isDev) {
      mainWindow.webContents.openDevTools({ mode: 'detach' });
    }
  });

  // Open external links in system browser
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  // Custom menu (disable default menu)
  Menu.setApplicationMenu(null);
}

// ─── System Tray ────────────────────────────────────────────────────────────

function createTray() {
  const iconPath = path.join(__dirname, '..', 'assets', 'tray-icon.png');
  const icon = fs.existsSync(iconPath)
    ? nativeImage.createFromPath(iconPath)
    : nativeImage.createEmpty();

  tray = new Tray(icon);
  tray.setToolTip('IntentOS — AI Desktop Automation');

  const contextMenu = Menu.buildFromTemplate([
    {
      label: 'Show IntentOS',
      click: () => {
        if (mainWindow) {
          mainWindow.show();
          mainWindow.focus();
        }
      },
    },
    { type: 'separator' },
    {
      label: 'Quit',
      click: () => {
        app.quit();
      },
    },
  ]);

  tray.setContextMenu(contextMenu);
  tray.on('double-click', () => {
    if (mainWindow) {
      mainWindow.show();
      mainWindow.focus();
    }
  });
}

// ─── IPC Handlers ────────────────────────────────────────────────────────────

/** Window controls from the custom titlebar */
ipcMain.on('window:minimize', () => mainWindow?.minimize());
ipcMain.on('window:maximize', () => {
  if (mainWindow?.isMaximized()) {
    mainWindow.unmaximize();
  } else {
    mainWindow?.maximize();
  }
});
ipcMain.on('window:close', () => mainWindow?.close());
ipcMain.handle('window:isMaximized', () => mainWindow?.isMaximized());

/** Open a URL in the system default browser */
ipcMain.on('open:external', (_, url) => shell.openExternal(url));

/** Provide backend URL to renderer */
ipcMain.handle('get:backendUrl', () => BACKEND_URL);

// ─── App Lifecycle ────────────────────────────────────────────────────────────

app.whenReady().then(() => {
  startPythonBackend();
  createWindow();
  createTray();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

app.on('before-quit', () => {
  stopPythonBackend();
});

// Security: Prevent new windows
app.on('web-contents-created', (_, contents) => {
  contents.on('new-window', (event) => {
    event.preventDefault();
  });
});
