const { app, BrowserWindow } = require('electron');
const path = require('path');
const { spawn } = require('child_process');

let mainWindow;
let pythonProcess;

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 800,
    show: false, // Don't show until ready to prevent white screen
    backgroundColor: '#0a0a0f', // Match IntentOS dark theme background
    webPreferences: {
      nodeIntegration: true,
      contextIsolation: false
    }
  });

  mainWindow.setMenuBarVisibility(false);

  // Load the React app from the build folder
  const startUrl = `file://${path.join(__dirname, '../build/index.html')}`;
  
  // 4 second delay before loading UI
  setTimeout(() => {
    mainWindow.loadURL(startUrl).catch(err => {
      console.error('Failed to load React app:', err);
    });
    
    mainWindow.once('ready-to-show', () => {
      mainWindow.show();
    });
  }, 4000);

  mainWindow.on('closed', function () {
    mainWindow = null;
  });
}

function startBackend() {
  try {
    const scriptPath = path.join(__dirname, '../backend/app.py');
    pythonProcess = spawn('python', [scriptPath], {
      cwd: path.join(__dirname, '../backend'),
      detached: false
    });

    pythonProcess.stdout.on('data', (data) => {
      console.log(`Backend stdout: ${data}`);
    });

    pythonProcess.stderr.on('data', (data) => {
      console.error(`Backend stderr: ${data}`);
    });

    pythonProcess.on('error', (err) => {
      console.error('Failed to start python backend:', err);
    });
  } catch (err) {
    console.error('Error in startBackend:', err);
  }
}

app.whenReady().then(() => {
  // Start Python backend automatically
  startBackend();
  createWindow();

  app.on('activate', function () {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', function () {
  if (process.platform !== 'darwin') app.quit();
});

// Clean up python process on exit
app.on('will-quit', () => {
  if (pythonProcess) {
    pythonProcess.kill();
  }
});
