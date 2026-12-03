// The only bridge between the screens and the desktop: notifications, pop-out windows, start-with-Windows.
const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('aexo', {
  platform: process.platform,
  notify: (title, body) => ipcRenderer.send('notify', String(title).slice(0, 120), String(body || '').slice(0, 300)),
  popOut: route => ipcRenderer.send('pop-out', String(route)),
  getAutostart: () => ipcRenderer.invoke('autostart:get'),
  setAutostart: on => ipcRenderer.invoke('autostart:set', !!on),
  restartEngine: () => ipcRenderer.invoke('engine:start'),
})
