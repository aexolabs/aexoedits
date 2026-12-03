// Renders the app icons from the glyph (the Aexo Labs A-flask with a brass play mark, brand kit v1): PNGs for the app and phone, plus icon.ico.
// Run: app\node_modules\electron\dist\electron.exe app\scripts\icons.cjs
const { app, BrowserWindow } = require('electron')
const fs = require('fs')
const path = require('path')

const A = path.rconst svg = (size, round) => `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 1024 1024">
  <rect width="1024" height="1024" rx="${round ? 230 : 0}" fill="#1F3D2B"/>
  <g transform="translate(262 196) scale(3.125) translate(-20 0)" fill="#F3EBDD">
  <path d="M80 74V106L35 194Q29 208 44 208H58Q66 208 70 200Q100 150 130 200Q134 208 142 208H156Q171 208 165 194L120 106V74" fill="none" stroke="#F3EBDD" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="106" cy="46" r="8.5"/><circle cx="91" cy="26" r="5.5"/><circle cx="108" cy="9" r="3.5"/>
  <path fill="#B8955A" d="M90 120L116 136L90 152Z"/></g></svg>`

.6 15v13"/></g></svg>`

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
