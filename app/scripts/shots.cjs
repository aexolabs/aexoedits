// Screenshots of every app page, PC (1440 wide) and phone (390 wide at 2x), full length, for design review.
// Client video and frames are hidden in the shots. Output: .pipeline\screens\ (not in git).
// Run: app\node_modules\electron\dist\electron.exe app\scripts\shots.cjs [light|dark]
const { app, BrowserWindow, nativeTheme } = require('electron')
const fs = require('fs')
const path = require('path')

const ENGINE = 'http://127.0.0.1:8766'
const OUT = path.resolve(__dirname, '..', '..', '.pipeline', 'screens')
const HIDE = 'video, img[src^="/f/"] { visibility: hidden !important; } .dock { display: none !important; } * { animation: none !important; transition: none !important; }'
const theme = process.argv.find(a => a === 'dark' || a === 'light') || 'light'

let win = null, n = 0
async function shot(route, name, phone, W = 1440, Hh = 900, tag = '') {
  const z = phone ? 2 : 1, w = phone ? 390 : W, h = phone ? 844 : Hh
  if (!win) {
    win = new BrowserWindow({ show: false, frame: false, enableLargerThanScreen: true, useContentSize: true, webPreferences: { partition: 'shots' } })
    win.webContents.on('dom-ready', () => win.webContents.insertCSS(HIDE))
  }
  win.setContentSize(w * z, h * z)
  win.webContents.setZoomFactor(z)  // zoom is kept per site: set it before the load so the page measures its real width
  // a unique query makes every shot a full page load (a hash-only change is refused by loadURL)
  await win.loadURL(`${ENGINE}/?shot=${n++}#${route}`)
  win.webContents.setZoomFactor(z)
  await new Promise(r => setTimeout(r, 2600))
  // grow the window to the page's full length (the view scrolls inside the app shell)
  const full = await win.webContents.executeJavaScript(`(() => { const v = document.querySelector('.view'); return v ? v.scrollHeight + v.getBoundingClientRect().top : innerHeight })()`)
  const oneScreen = W > 1440 || /^(video|refchart)\//.test(route)  // big screens, and pages whose player height follows the window
  const H = oneScreen ? h : Math.min(phone ? 3400 : 2600, Math.max(h, Math.ceil(full) + (phone ? 90 : 10)))  // big screens: one screenful
  win.setContentSize(w * z, H * z)
  await new Promise(r => setTimeout(r, 900))
  const img = await win.webContents.capturePage()
  fs.writeFileSync(path.join(OUT, `${tag || (phone ? 'phone' : 'pc')}-${name}.png`), img.toPNG())
}

app.whenReady().then(async () => {
  nativeTheme.themeSource = theme
  fs.mkdirSync(OUT, { recursive: true })
  // the newest video in the work folder stands in for "a video" (SHOT_VIDEO=Profile/video to pick one)
  const ov = await (await fetch('http://127.0.0.1:' + (process.env.AEXO_ENGINE_PORT || 8766) + '/api/overview')).json().catch(() => ({ videos: [] }))
  const v = process.env.SHOT_VIDEO || (ov.videos[0] ? `${ov.videos[0].client}/${ov.videos[0].vid}` : 'General/none')
  const pages = [
    ['home', '01-home'], [`work/${v.split('/')[0]}`, '02-work'], [`video/${v}`, '03-video'], ['queue', '04-queue'],
    ['library', '08-library'], ['edit', '09-editor-home'], [`edit/${v}`, '10-editor'], ['settings', '11-settings'],
    [`doc/${encodeURIComponent('PRIVACY.md')}`, '12-doc'],
  ]
  for (const [route, name] of pages) for (const phone of [false, true]) await shot(route, name, phone)
  await shot('home', '13-home-pinned', false, 2560, 1440, 'screen32in')  // wide: pinned pages on the side
  await shot('home', '14-home', false, 1024, 700, 'screen11in')
  console.log(`${pages.length * 2} screenshots in ${OUT}`)
  app.quit()
})
