/**
 * IntentOS — Electron Preload Script
 * Exposes a safe, typed API bridge between the renderer and the main process
 * via contextBridge. No Node APIs are exposed directly.
 */

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('intentOS', {
  minimize: () => ipcRenderer.send('window:minimize'),
  maximize: () => ipcRenderer.send('window:maximize'),
  close: () => ipcRenderer.send('window:close'),

  // ── Window Controls ────────────────────────────────────────────────────────
  window: {
    minimize: () => ipcRenderer.send('window:minimize'),
    maximize: () => ipcRenderer.send('window:maximize'),
    close: () => ipcRenderer.send('window:close'),
    isMaximized: () => ipcRenderer.invoke('window:isMaximized'),
  },

  // ── External Links ─────────────────────────────────────────────────────────
  openExternal: (url) => ipcRenderer.send('open:external', url),

  // ── Backend ────────────────────────────────────────────────────────────────
  getBackendUrl: () => ipcRenderer.invoke('get:backendUrl'),

  // ── Platform Info ─────────────────────────────────────────────────────────
  platform: process.platform,
  version: process.versions.electron,
});
