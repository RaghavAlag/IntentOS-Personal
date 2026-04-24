const { app, BrowserWindow, ipcMain, shell, Menu, Tray, nativeImage } = require('electron');
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');
const isDev = !app.isPackaged;

let mainWindow = null;
let tray = null;
let backend = null;
let isQuiting = false;

const BACKEND_PORT = process.env.FLASK_PORT || 5000;
const BACKEND_URL = `http://127.0.0.1:${BACKEND_PORT}`;
const ROOT_DIR = path.join(__dirname, '..');

const singleLock = app.requestSingleInstanceLock();
if (!singleLock) {
  app.quit();
  process.exit(0);
}

app.on('second-instance', () => {
  if (mainWindow) {
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.show();
    mainWindow.focus();
  }
});

function startBackend() {
  if (backend) return;
  const backendScript = isDev
    ? path.join('backend', 'app.py')
    : path.join(process.resourcesPath, 'backend', 'app.py');
  const args = [backendScript];

  // Requested launch pattern: spawn('python', ['backend/app.py'])
  backend = spawn('python', args, {
    cwd: isDev ? ROOT_DIR : process.resourcesPath,
    env: { ...process.env, FLASK_HOST: '127.0.0.1', FLASK_PORT: String(BACKEND_PORT) },
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  backend.stdout.on('data', (d) => console.log(`[Backend] ${String(d).trim()}`));
  backend.stderr.on('data', (d) => console.error(`[Backend ERR] ${String(d).trim()}`));
  backend.on('close', () => {
    backend = null;
  });
}

function stopBackend() {
  if (backend) {
    backend.kill('SIGTERM');
    backend = null;
  }
}

function showWindow() {
  if (!mainWindow) return;
  mainWindow.show();
  mainWindow.focus();
}

function hideWindow() {
  if (!mainWindow) return;
  mainWindow.hide();
}

function createWindow() {
  const iconPath = path.join(ROOT_DIR, 'assets', 'icon.png');
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    center: true,
    frame: false,
    show: false,
    opacity: 0,
    backgroundColor: '#0b0b10',
    icon: fs.existsSync(iconPath) ? iconPath : undefined,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  const targetUrl = isDev
    ? 'http://localhost:3000'
    : `file://${path.join(ROOT_DIR, 'build', 'index.html')}`;
  mainWindow.loadURL(targetUrl);

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
    let opacity = 0;
    const fade = setInterval(() => {
      opacity += 0.1;
      mainWindow.setOpacity(Math.min(opacity, 1));
      if (opacity >= 1) clearInterval(fade);
    }, 20);
  });

  // Minimize-to-tray behavior.
  mainWindow.on('minimize', (event) => {
    event.preventDefault();
    hideWindow();
  });

  // Closing window hides to tray unless quitting.
  mainWindow.on('close', (event) => {
    if (!isQuiting) {
      event.preventDefault();
      hideWindow();
    }
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });

  Menu.setApplicationMenu(null);
}

function createTray() {
  const trayPath = path.join(ROOT_DIR, 'assets', 'tray-icon.png');
  const fallbackPath = path.join(ROOT_DIR, 'assets', 'icon.png');
  const trayIconPath = fs.existsSync(trayPath) ? trayPath : fallbackPath;
  const trayImage = fs.existsSync(trayIconPath)
    ? nativeImage.createFromPath(trayIconPath)
    : nativeImage.createEmpty();

  tray = new Tray(trayImage);
  tray.setToolTip('IntentOS');
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: 'Show', click: showWindow },
    { label: 'Hide', click: hideWindow },
    { type: 'separator' },
    {
      label: 'Quit',
      click: () => {
        isQuiting = true;
        app.quit();
      },
    },
  ]));

  tray.on('double-click', showWindow);
}

ipcMain.on('window:minimize', () => mainWindow?.minimize());
ipcMain.on('window:maximize', () => {
  if (!mainWindow) return;
  if (mainWindow.isMaximized()) mainWindow.unmaximize();
  else mainWindow.maximize();
});
ipcMain.on('window:close', () => mainWindow?.close());
ipcMain.handle('window:isMaximized', () => !!mainWindow?.isMaximized());
ipcMain.on('open:external', (_, url) => shell.openExternal(url));
ipcMain.handle('get:backendUrl', () => BACKEND_URL);

app.whenReady().then(() => {
  startBackend();
  createWindow();
  createTray();
});

app.on('before-quit', () => {
  isQuiting = true;
  stopBackend();
});

app.on('window-all-closed', (event) => {
  if (!isQuiting) {
    event.preventDefault();
  }
});
