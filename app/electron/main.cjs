// AexoEdits desktop shell: one window (tabs pop out into more), tray, notifications, start-with-Windows option.
// The screens and data come from the local engine (tools/engine.py, http://127.0.0.1:8766); this file only wraps them.
const { app, BrowserWindow, Tray, Menu, Notification, ipcMain, shell, nativeImage, dialog } = require('electron')
const { spawn, execFile, execFileSync } = require('child_process')
const path = require('path')

// Crash log on C: so it survives a D: drive drop (2026-11-20: the SN770 fell off the bus and took the app down):
// %LOCALAPPDATA%\AexoEdits\logs\app.log + local crash dumps in logs\dumps (never uploaded).
const fs = require('fs')
const LOGDIR = path.join(process.env.LOCALAPPDATA || app.getPath('userData'), 'AexoEdits', 'logs')
try { fs.mkdirSync(LOGDIR, { recursive: true }) } catch { /* logging must never stop the app */ }
app.setPath('crashDumps', path.join(LOGDIR, 'dumps'))
require('electron').crashReporter.start({ uploadToServer: false })
function log(...a) {
  try { fs.appendFileSync(path.join(LOGDIR, 'app.log'), `${new Date().toISOString()} ${a.map(String).join(' ')}\n`) } catch { /* D: or C: full */ }
}
process.on('uncaughtException', e => log('uncaught:', e && e.stack || e))
process.on('unhandledRejection', e => log('unhandled rejection:', e && e.stack || e))
app.on('render-process-gone', (_e, wc, d) => log('window crashed:', d.reason, 'exit', d.exitCode, wc.getURL()))
app.on('child-process-gone', (_e, d) => log('helper crashed:', d.type, d.reason, 'exit', d.exitCode))
log('start', process.versions.electron)

const ENGINE = 'http://127.0.0.1:' + (process.env.AEXO_ENGINE_PORT || 8766)  // another port if 8766 is taken
// the code folder: the repo when run from source (D:\VideoPipeline), resources\code inside an installed copy
const ROOT = app.isPackaged ? path.join(process.resourcesPath, 'code') : path.resolve(__dirname, '..', '..')
const PYW = process.platform === 'win32' ? path.join(ROOT, 'venv', 'Scripts', 'pythonw.exe') : path.join(ROOT, 'venv', 'bin', 'python')
const ICON = path.join(__dirname, 'icon.png')
let tray = null
// Phone access follows the app (user, 2026-11-19 + 2026-11-23): Tailscale and ntfy alerts start with AexoEdits and
// close with it. Start: Tailscale's tray app (on Windows the service waits in "NoState" without it), wait until it is
// connected, serve the private address, alerts on (.pipeline/alerts.on, read by pipeline.push). Quit: serve off,
// alerts off, Tailscale's tray app closed (the PC leaves the tailnet). The tailnet policy stays as it is.
// Only after Settings -> Phone -> Set up (.pipeline/phone.json); without it the app leaves Tailscale alone.
// shortcut: if the app is killed instead of quit, all of it stays on until the next start + quit.
const TS = process.platform === 'win32' ? 'C:\\Program Files\\Tailscale\\tailscale.exe' : 'tailscale'
const TS_GUI = 'C:\\Program Files\\Tailscale\\tailscale-ipn.exe'
// the user's work folder (profiles, state): same order as tools/paths.py. The engine writes work.txt on first start.
function workDir() {
  if (process.env.AEXO_WORK) return process.env.AEXO_WORK
  try { const l = fs.readFileSync(path.join(app.getPath('appData'), 'AexoEdits', 'work.txt'), 'utf8').split(/\r?\n/)[0].trim(); if (l) return l } catch {}
  try { if (fs.readdirSync(ROOT, { withFileTypes: true }).some(d => d.isDirectory() && !/^[._]/.test(d.name) && fs.existsSync(path.join(ROOT, d.name, 'edits')))) return ROOT } catch {}
  return path.join(app.getPath('documents'), 'AexoEdits')
}
const ALERTS = () => path.join(workDir(), '.pipeline', 'alerts.on')
let phoneOn = false
const tsState = () => new Promise(ok => execFile(TS, ['status', '--json'], { windowsHide: true, timeout: 5000 },
  (_e, out) => { try { ok(JSON.parse(out).BackendState) } catch { ok('') } }))
async function phoneAccess(on) {
  if (!fs.existsSync(path.join(workDir(), '.pipeline', 'phone.json'))) return  // opt-in: never touch Tailscale until phone setup ran
  if (on) {
    try { fs.mkdirSync(path.dirname(ALERTS()), { recursive: true }); fs.writeFileSync(ALERTS(), new Date().toISOString()) } catch (e) { log('alerts on failed:', e.message) }
    if (process.platform === 'win32' && await tsState() !== 'Running' && fs.existsSync(TS_GUI)) {
      spawn(TS_GUI, [], { detached: true, stdio: 'ignore', windowsHide: true }).unref()
      for (let i = 0; i < 40 && await tsState() !== 'Running'; i++) await new Promise(r => setTimeout(r, 750))
    }
    const st = await tsState()
    phoneOn = st === 'Running' && await new Promise(ok => execFile(TS, ['serve', '--bg', ENGINE], { windowsHide: true, timeout: 15000 }, err => ok(!err)))
    log('phone access', phoneOn ? 'on' : `off (Tailscale: ${st || 'not found'})`)
    trayMenu()
    return
  }
  try { fs.rmSync(ALERTS(), { force: true }) } catch { /* already off */ }
  try { execFileSync(TS, ['serve', '--https=443', 'off'], { windowsHide: true, timeout: 8000 }) } catch { /* Tailscale missing or stopped */ }
  if (process.platform === 'win32') try { execFileSync('taskkill', ['/IM', 'tailscale-ipn.exe', '/F'], { windowsHide: true, timeout: 8000 }) } catch { /* not running */ }
  phoneOn = false
  log('phone access off: Tailscale closed, alerts off')
}
let quitting = false
const windows = new Set()

if (!app.requestSingleInstanceLock()) app.quit()
app.setAppUserModelId('AexoLabs.AexoEdits')                 // Windows groups notifications under this name

async function up() {
  try { return (await fetch(`${ENGINE}/api/stamp`, { signal: AbortSignal.timeout(1500) })).ok } catch { return false }
}

let starting = null  // one engine start at a time (the window and app start-up both ask)
function ensureEngine() { return starting || (starting = startEngine().finally(() => { starting = null })) }
async function startEngine() {
  if (await up()) return true
  if (!fs.existsSync(PYW)) { runSetup(); return false }
  log('engine not answering: starting it')
  spawn(PYW, [path.join(ROOT, 'tools', 'engine.py')], { cwd: ROOT, detached: true, stdio: 'ignore', windowsHide: true }).unref()
  for (let i = 0; i < 40; i++) { await new Promise(r => setTimeout(r, 500)); if (await up()) return true }
  return false
}

// First start of an installed copy: no Python environment yet. Run setup.ps1 in a window the user can watch
// (it asks before each download); the waiting screen opens the app by itself when the engine answers.
let setupStarted = false
function runSetup() {
  if (setupStarted) return
  setupStarted = true
  log('no Python environment: running setup')
  const ps1 = path.join(ROOT, 'setup.ps1')
  if (process.platform === 'win32' && fs.existsSync(ps1))
    spawn('cmd.exe', ['/c', 'start', 'AexoEdits setup', 'powershell', '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', ps1, '-Installed'],
      { cwd: ROOT, detached: true, stdio: 'ignore' }).unref()
}

// A plain local screen while the engine starts (never an empty black window). Our own text only: nothing from outside.
function statusPage(dark, title, body) {
  const [bg, fg] = dark ? ['#0F1F15', '#F0E9DC'] : ['#EAE2D3', '#142A1D']
  return 'data:text/html;charset=utf-8,' + encodeURIComponent(`<!doctype html><title>AexoEdits</title>
<body style="margin:0;height:100vh;display:grid;place-items:center;font:15px/1.5 system-ui,sans-serif;background:${bg};color:${fg}">
<div style="text-align:center;max-width:440px;padding:24px"><div style="font-size:20px;font-weight:600">${title}</div>
<p style="opacity:.7">${body}</p></div>`)
}

const loading = new WeakSet()
async function loadApp(win, route, dark) {
  if (loading.has(win)) return
  loading.add(win)
  try {
    for (let i = 0; !win.isDestroyed(); i++) {
      if (await up()) { if (!win.isDestroyed()) win.loadURL(`${ENGINE}/${route ? '#' + route : ''}`); return }
      if (i === 0) { win.loadURL(statusPage(dark, 'Starting AexoEdits…', 'Waking up the engine. After a restart this can take a little while.')); ensureEngine() }
      if (setupStarted && i % 10 === 0 && fs.existsSync(PYW)) ensureEngine()  // retried until setup has installed everything
      if (i === 3 && setupStarted) win.loadURL(statusPage(dark, 'Finishing setup', 'A setup window installs the free tools and models AexoEdits needs (it asks before each download). AexoEdits opens here by itself when it is done.'))
      if (i === 60 && !setupStarted) {
        log('engine did not answer within 60 s')
        win.loadURL(statusPage(dark, 'The engine is taking long to start', `AexoEdits keeps trying and opens by itself when it answers. Details: ${LOGDIR}`))
      }
      await new Promise(r => setTimeout(r, 1000))
    }
  } finally { loading.delete(win) }
}

function openWindow(route = '') {
  const dark = require('electron').nativeTheme.shouldUseDarkColors
  const win = new BrowserWindow({
    width: route ? 1180 : 1480, height: route ? 820 : 940, minWidth: 760, minHeight: 520,
    backgroundColor: dark ? '#0F1F15' : '#EAE2D3', icon: ICON, title: 'AexoEdits', show: false,
    titleBarStyle: 'hidden',
    titleBarOverlay: { color: '#00000000', symbolColor: dark ? '#D9D2C2' : '#56635A', height: 44 },
    webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  })
  if (process.platform === 'win32') {  // taskbar button + pin show our icon, not stock electron.exe's atom
    win.setAppDetails({ appId: 'AexoLabs.AexoEdits', appIconIndex: 0, relaunchDisplayName: 'AexoEdits',
      appIconPath: app.isPackaged ? process.execPath : path.join(__dirname, 'icon.ico'),
      relaunchCommand: app.isPackaged ? `"${process.execPath}"` : `"${process.execPath}" "${app.getAppPath()}"` })
  }
  loadApp(win, route, dark)
  // the engine went away (restart, crash, slow disk): show the waiting screen and come back by itself
  win.webContents.on('did-fail-load', (_e, code, desc, url, isMain) => {
    if (isMain && url.startsWith(ENGINE)) { log('page failed to load:', code, desc); loadApp(win, route, dark) }
  })
  win.once('ready-to-show', () => win.show())
  // only our own screens inside the app; anything else opens in the normal browser
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith(ENGINE)) { openWindow(url.split('#')[1] || ''); return { action: 'deny' } }
    openOut(url); return { action: 'deny' }
  })
  win.webContents.on('will-navigate', (e, url) => { if (!url.startsWith(ENGINE)) { e.preventDefault(); openOut(url) } })
  win.on('close', e => {  // closing the last window keeps AexoEdits in the tray
    if (!quitting && windows.size === 1) { e.preventDefault(); win.hide() }
  })
  win.on('closed', () => windows.delete(win))
  win.on('unresponsive', () => log('window not responding:', route || 'main'))
  win.on('responsive', () => log('window responding again:', route || 'main'))
  windows.add(win)
  return win
}

// the app lives in the tray, so a reopened window would keep showing the old build: reload when app/dist changed
const BUILD = path.join(ROOT, 'app', 'dist', 'index.html')
const built = () => { try { return require('fs').statSync(BUILD).mtimeMs } catch { return 0 } }
let loadedBuild = built()

function mainWindow() {
  const w = [...windows][0]
  if (!w) return openWindow()
  if (built() !== loadedBuild) { loadedBuild = built(); for (const x of windows) x.webContents.reloadIgnoringCache() }
  if (w.isMinimized()) w.restore(); w.show(); w.focus(); return w
}

async function trayMenu() {
  let line = 'Engine not reachable', paused = false
  try {
    const q = await (await fetch(`${ENGINE}/api/system`)).json()
    const items = q.queue.items
    const run = items.find(i => i.status === 'running')
    const wait = items.filter(i => i.status === 'queued').length
    paused = q.queue.paused
    line = run ? `Running: ${run.cmd[0]} ${run.cmd[1]?.split(/[\\/]/).pop() || ''}` : q.queue.waiting || (wait ? `${wait} waiting` : 'Queue idle')
  } catch { /* engine down */ }
  tray.setToolTip(`AexoEdits · ${line}`)
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: 'Open AexoEdits', click: mainWindow },
    { label: line, enabled: false },
    { label: phoneOn ? 'Phone + alerts: on (off when you quit)' : 'Phone access: off (Tailscale not connected)', enabled: false },
    { label: paused ? 'Resume queue' : 'Pause queue', click: () => queueAction(paused ? 'resume' : 'pause') },
    { type: 'separator' },
    { label: 'Quit AexoEdits', click: () => { quitting = true; app.quit() } },
  ]))
}

async function queueAction(action) {
  try { await fetch(`${ENGINE}/api/queue`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: ENGINE }, body: JSON.stringify({ action }) }) } catch { /* ignore */ }
  trayMenu()
}

ipcMain.on('notify', (_e, title, body) => {
  if (Notification.isSupported()) new Notification({ title, body, icon: ICON, silent: true }).show()  // the page plays its own soft chime
})
ipcMain.on('pop-out', (_e, route) => openWindow(String(route || '')))
ipcMain.handle('engine:start', () => startEngine().catch(() => false))
ipcMain.handle('autostart:get', () => app.getLoginItemSettings().openAtLogin)
ipcMain.handle('autostart:set', (_e, on) => { app.setLoginItemSettings({ openAtLogin: !!on, args: ['--hidden'] }); return app.getLoginItemSettings().openAtLogin })

// links leave the app only as web pages, never file:, smb: or app protocols
function openOut(url) { if (/^https?:\/\//i.test(url)) shell.openExternal(url) }

app.on('second-instance', () => mainWindow())
// From source, Windows takes the taskbar icon for our app id from a Start menu shortcut carrying that id;
// without one it falls back to electron.exe's atom. Keep that shortcut (and the desktop one, if any) pointing at our icon.
function brandShortcuts() {
  if (process.platform !== 'win32' || app.isPackaged) return
  const link = { target: process.execPath, args: `"${app.getAppPath()}"`, icon: path.join(__dirname, 'icon.ico'), iconIndex: 0,
    appUserModelId: 'AexoLabs.AexoEdits', description: 'AexoEdits' }
  const start = path.join(app.getPath('appData'), 'Microsoft', 'Windows', 'Start Menu', 'Programs', 'AexoEdits.lnk')
  try { shell.writeShortcutLink(start, 'create', link) } catch (e) { log('start menu shortcut:', e.message) }
  // Electron may leave its own "Electron.lnk" with our app id and its atom icon, and the taskbar can pick that one
  const dir = path.dirname(start)
  for (const f of require('fs').readdirSync(dir).filter(n => n.toLowerCase().endsWith('.lnk') && n !== 'AexoEdits.lnk')) {
    try { if (shell.readShortcutLink(path.join(dir, f)).appUserModelId === link.appUserModelId) shell.writeShortcutLink(path.join(dir, f), 'update', link) }
    catch {}  // not a readable shortcut: not ours
  }
  const desk = path.join(app.getPath('desktop'), 'AexoEdits.lnk')
  try { if (require('fs').existsSync(desk)) shell.writeShortcutLink(desk, 'update', link) } catch (e) { log('desktop shortcut:', e.message) }
}
app.whenReady().then(async () => {
  brandShortcuts()
  tray = new Tray(nativeImage.createFromPath(ICON).resize({ width: 16, height: 16 }))
  tray.on('click', mainWindow)
  const ses = require('electron').session.defaultSession
  // pages get only what the app uses (copy buttons, full-screen video); no camera, mic, location or web notifications
  const OK_PERMS = new Set(['clipboard-sanitized-write', 'fullscreen'])
  ses.setPermissionRequestHandler((_wc, perm, cb) => cb(OK_PERMS.has(perm)))
  ses.setPermissionCheckHandler((_wc, perm) => OK_PERMS.has(perm))
  await ses.clearCache()  // never start on a page cached from an older build
  if (!process.argv.includes('--hidden')) openWindow()  // at once: it shows a waiting screen until the engine answers
  await ensureEngine()
  phoneAccess(true)
  trayMenu(); setInterval(trayMenu, 10000)
})
app.on('window-all-closed', e => e.preventDefault())  // stay in the tray
// Quitting with jobs left: they run in their own worker (a crash in a job can't take the app down, and the other way
// round), so ask whether they keep going in the background or stop after the current one. Never kill a job silently.
let asked = false
app.on('before-quit', e => {
  quitting = true
  if (asked) return
  let q = {}
  try { q = JSON.parse(fs.readFileSync(path.join(workDir(), '.pipeline', 'queue.json'), 'utf8')) } catch { return }
  const left = (q.items || []).filter(i => i.status === 'queued' || i.status === 'running').length
  if (!left || q.paused) return
  e.preventDefault()
  asked = true
  dialog.showMessageBox({ type: 'question', title: 'AexoEdits', message: `${left} job${left === 1 ? '' : 's'} still in the queue`,
    detail: 'They can keep running in the background (opening AexoEdits again shows them), or stop after the current job.',
    buttons: ['Keep running in the background', 'Stop after the current job', 'Cancel'], defaultId: 0, cancelId: 2, noLink: true })
    .then(async ({ response }) => {
      if (response === 2) { asked = false; quitting = false; return }
      if (response === 1) {
        try { await fetch(`${ENGINE}/api/queue`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'pause' }) }) }
        catch { log('could not pause the queue on quit') }
      }
      log('quit with', left, 'jobs:', response === 1 ? 'stop after current' : 'keep running')
      app.quit()
    })
})
app.on('will-quit', () => { log('quit'); phoneAccess(false) })
