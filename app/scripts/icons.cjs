// Renders the app icons from src/brand/aexoedits-icon.svg (Aexo Labs brand kit v3: the folded-band A with a brass camera):
// PNGs for the app and phone, plus icon.ico.
// Run from the repo root: app/node_modules/electron/dist/electron.exe app/scripts/icons.cjs
const { app, BrowserWindow } = require('electron')
const fs = require('fs')
const path = require('path')

const A = path.resolve(__dirname, '..')
const ICON = fs.readFileSync(path.join(A, 'src', 'brand', 'aexoedits-icon.svg'), 'utf8')
// iOS rounds the corners itself, so the apple-touch icon is drawn square
const svg = (size, round) => ICON.replace('width="512" height="512"', `width="${size}" height="${size}"`)
  .replace('rx="112"', round ? 'rx="112"' : 'rx="0"')

async function render(win, size, round) {
  const html = `<html><body style="margin:0;background:transparent">${svg(size, round)}</body></html>`
  win.setContentSize(size, size)
  await win.loadURL('data:text/html;base64,' + Buffer.from(html).toString('base64'))
  await new Promise(r => setTimeout(r, 150))
  return (await win.webContents.capturePage({ x: 0, y: 0, width: size, height: size })).resize({ width: size, height: size }).toPNG()
}

// .ico with PNG-compressed entries (Windows Vista and later read these)
function ico(pngs) {
  const head = Buffer.alloc(6 + 16 * pngs.length)
  head.writeUInt16LE(0, 0); head.writeUInt16LE(1, 2); head.writeUInt16LE(pngs.length, 4)
  let off = head.length
  pngs.forEach(([size, buf], i) => {
    const e = 6 + 16 * i
    head.writeUInt8(size >= 256 ? 0 : size, e); head.writeUInt8(size >= 256 ? 0 : size, e + 1)
    head.writeUInt16LE(1, e + 4); head.writeUInt16LE(32, e + 6); head.writeUInt32LE(buf.length, e + 8); head.writeUInt32LE(off, e + 12)
    off += buf.length
  })
  return Buffer.concat([head, ...pngs.map(p => p[1])])
}

app.whenReady().then(async () => {
  const win = new BrowserWindow({ show: false, frame: false, transparent: true, useContentSize: true, webPreferences: { offscreen: true } })
  const out = {
    'electron/icon.png': [512, true], 'public/icon.png': [512, true], 'public/icon-512.png': [512, true],
    'public/icon-192.png': [192, true], 'public/apple-touch-icon.png': [180, false],  // iOS rounds the corners itself
  }
  for (const [f, [size, round]] of Object.entries(out)) fs.writeFileSync(path.join(A, f), await render(win, size, round))
  const sizes = [16, 24, 32, 48, 64, 256]
  const pngs = []
  for (const s of sizes) pngs.push([s, await render(win, s, true)])
  fs.writeFileSync(path.join(A, 'electron', 'icon.ico'), ico(pngs))
  console.log('icons written')
  app.quit()
})
