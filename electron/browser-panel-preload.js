const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('browserPanel', {
  back: () => ipcRenderer.send('browser:back'),
  forward: () => ipcRenderer.send('browser:forward'),
  refresh: () => ipcRenderer.send('browser:refresh'),
  close: () => ipcRenderer.send('browser:close'),
  navigate: (url) => ipcRenderer.send('browser:navigate', url),
  onStateUpdate: (callback) => {
    if (typeof callback !== 'function') return () => {};
    const listener = (_, state) => callback(state);
    ipcRenderer.on('browser:update-state', listener);
    return () => ipcRenderer.removeListener('browser:update-state', listener);
  },
});
