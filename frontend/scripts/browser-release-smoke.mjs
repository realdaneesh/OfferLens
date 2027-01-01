import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtemp, readFile, writeFile, rm, mkdir } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'

const site = process.env.OFFERLENS_SITE_URL ?? 'http://127.0.0.1:5173'
const api = process.env.OFFERLENS_HEALTH_URL ?? 'http://127.0.0.1:8000/health'
const root = resolve(import.meta.dirname, '../..')
const outputs = process.env.OFFERLENS_SCREENSHOT_DIR ?? join(root, 'screenshots', 'phase10b')
const profile = await mkdtemp(join(tmpdir(), 'offerlens-phase2-chrome-'))
const downloads = join(profile, 'downloads')
const children = []
let socket

function start(command, args, cwd) {
  const child = spawn(command, args, { cwd, stdio: 'ignore', windowsHide: true })
  child.on('error', (error) => console.error(error))
  children.push(child)
  return child
}
async function until(label, read) {
  for (let attempt = 0; attempt < 80; attempt++) {
    try {
      const result = await read()
      if (result) return result
    } catch (error) {
      if (attempt === 79) throw error
    }
    await delay(150)
  }
  throw new Error('Timed out waiting for ' + label)
}
async function stop(child) {
  if (child.exitCode !== null || child.signalCode !== null || !child.pid) return
  const task = spawn('taskkill.exe', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true })
  await Promise.race([new Promise((resolve) => task.once('exit', resolve)), delay(3000)])
}

try {
  if (!await fetch(api).then((response) => response.ok).catch(() => false)) {
    start(join(root, 'backend', '.venv', 'Scripts', 'python.exe'),
      ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000'], join(root, 'backend'))
  }
  if (!await fetch(site).then((response) => response.ok).catch(() => false)) {
    start(process.execPath, [join(root, 'frontend', 'node_modules', 'vite', 'bin', 'vite.js'), '--host', '127.0.0.1', '--port', '5173'], join(root, 'frontend'))
  }
  for (const url of [site, api]) await until(url, async () => (await fetch(url)).ok)
  console.log('Frontend and backend are running.')

  start(process.env.OFFERLENS_BROWSER_PATH ?? 'C:/Program Files/Google/Chrome/Application/chrome.exe', [
    '--headless', '--no-first-run', '--disable-background-networking', '--disable-gpu', '--no-sandbox',
    ...(process.env.OFFERLENS_LOCAL_SELF_SIGNED === '1' ? ['--ignore-certificate-errors'] : []),
    '--remote-debugging-port=0', '--user-data-dir=' + profile, 'about:blank',
  ], '.')
  const port = await until('Chrome debugger', async () => (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split(/\r?\n/)[0])
  const targets = await (await fetch('http://127.0.0.1:' + port + '/json/list', { signal: AbortSignal.timeout(5000) })).json()
  socket = new WebSocket(targets.find((target) => target.type === 'page').webSocketDebuggerUrl)
  await new Promise((resolve, reject) => {
    setTimeout(() => reject(new Error('Debugger WebSocket did not open')), 5000).unref()
    socket.addEventListener('open', resolve, { once: true })
    socket.addEventListener('error', reject, { once: true })
  })
  let id = 0
  const pending = new Map()
  const exceptions = []
  const errors = []
  const requests = []
  socket.addEventListener('message', ({ data }) => {
    const message = JSON.parse(data)
    if (message.method === 'Network.requestWillBeSent') requests.push(message.params.request.url)
    if (message.method === 'Log.entryAdded' && message.params.entry.level === 'error') errors.push(message.params.entry)
    if (message.method === 'Runtime.exceptionThrown') exceptions.push(message.params.exceptionDetails)
    const complete = pending.get(message.id)
    if (!complete) return
    clearTimeout(complete.timer)
    pending.delete(message.id)
    if (message.error) complete.reject(new Error(message.error.message))
    else complete.resolve(message.result)
  })
  function send(method, params = {}) {
    return new Promise((resolve, reject) => {
      const commandId = ++id
      const timer = setTimeout(() => { pending.delete(commandId); reject(new Error('CDP timed out: ' + method)) }, 30000)
      pending.set(commandId, { resolve, reject, timer })
      socket.send(JSON.stringify({ id: commandId, method, params }))
    })
  }
  async function evaluate(expression) {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description ?? result.exceptionDetails.text)
    return result.result.value
  }
  async function has(text) {
    await until(text, async () => await evaluate('document.querySelector("h1")?.textContent.includes(' + JSON.stringify(text) + ')'))
  }
  async function selector(query, expression) {
    return evaluate('document.querySelector(' + JSON.stringify(query) + ')' + expression)
  }
  async function click(query) { await selector(query, '.click()') }
  async function viewport(width, height, mobile = false) {
    await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile })
  }
  async function capture(name, full = false) {
    await mkdir(outputs, { recursive: true })
    const clip = full ? { x: 0, y: 0, width: await evaluate('document.documentElement.clientWidth'), height: await evaluate('document.documentElement.scrollHeight'), scale: 1 } : undefined
    const result = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: full, clip })
    await writeFile(join(outputs, name + '.png'), Buffer.from(result.data, 'base64'))
  }
  async function noOverflow(width) {
    assert.equal(await evaluate('innerWidth'), width); assert.equal(await evaluate('document.documentElement.scrollWidth'), await evaluate('document.documentElement.clientWidth'))
  }









  await send('Page.enable')
  await send('Runtime.enable')
  await send('Log.enable')
  await send('DOM.enable')
  await send('Network.enable')
  await mkdir(downloads, { recursive: true })
  await send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: downloads })
  await viewport(1440, 900)
  await send('Page.navigate', { url: site })
  await has('Read between')
  await noOverflow(1440)
  assert.equal(await evaluate('Array.from(document.querySelectorAll("a")).filter(a => ["/login", "/dashboard"].includes(a.getAttribute("href"))).length'), 0)
  await capture('desktop-landing')

  for (const path of ['/login', '/signup', '/recover', '/reset-password', '/auth/callback', '/dashboard']) {
    await send('Page.navigate', { url: site + path })
    await has('Page not found')
  }

  await send('Page.navigate', { url: site + '/analyse' })
  await has('Analyse your offer')
  await click('.input-modes button:nth-child(2)')
  await selector('#offer-text', '.focus()')
  const privateText = 'Company: Northwind Studio\nJob title: Product Designer\nStipend: INR 28000 per month\nNo registration fee is required.\nPRIVATE_FULL_DOCUMENT_SENTINEL'
  await send('Input.insertText', { text: privateText })
  await click('.analysis-actions button[type=submit]')
  await until('report', async () => Boolean(await selector('#analysis-report-heading', '?.textContent')))
  assert.ok((await evaluate('document.body.textContent')).includes('Export report'))
  assert.deepEqual(await evaluate('[Object.keys(localStorage), Object.keys(sessionStorage)]'), [[], []])
  await click('.analysis-report .report-export > button')
  assert.equal(await selector('.analysis-report .report-export-check input', '.checked'), false)
  await click('.analysis-report .report-export-actions .button-primary')
  const file = await until('analysis download', async () => readFile(join(downloads, 'offerlens-analysis.json'), 'utf8').catch(() => null))
  assert.equal(JSON.parse(file).kind, 'analysis')
  assert.ok(!file.includes('PRIVATE_FULL_DOCUMENT_SENTINEL'))
  assert.ok(!file.includes('sourceText'))
  await click('.analysis-report .analysis-actions > button')
  await click('.desktop-nav a[href="/compare"]')
  await has('Compare offers')
  assert.equal(await selector('.compare-scroll table', '?.dataset.offers'), '1')
  await click('.compare-page .report-export > button')
  await click('.compare-page .report-export-actions .button-primary')
  const compared = await until('comparison download', async () => readFile(join(downloads, 'offerlens-comparison.json'), 'utf8').catch(() => null))
  assert.equal(JSON.parse(compared).kind, 'comparison')
  assert.ok(!compared.includes('PRIVATE_FULL_DOCUMENT_SENTINEL'))

  await click('.desktop-nav a[href="/company-check"]')
  await has('Company Check')
  await selector('input[name="company_name"]', '.focus()')
  await send('Input.insertText', { text: 'Northwind Studio' })
  await click('.company-form button[type="submit"]')
  await until('company report', async () => Boolean(await selector('.company-results', '?.textContent')))
  await click('.company-results .report-export > button')
  await click('.company-results .report-export-actions .button-primary')
  const checked = await until('company download', async () => readFile(join(downloads, 'offerlens-company-check.json'), 'utf8').catch(() => null))
  assert.equal(JSON.parse(checked).kind, 'company_check')

  await viewport(390, 844, true)
  await send('Page.navigate', { url: site })
  await has('Read between')
  await noOverflow(390)
  await capture('mobile-landing')
  await click('.menu-toggle')
  assert.equal(await selector('#mobile-nav', '.hidden'), false)
  assert.equal(await evaluate('Array.from(document.querySelectorAll("#mobile-nav a")).filter(a => a.getAttribute("href") === "/login").length'), 0)
  await send('Page.navigate', { url: site + '/analyse' })
  await has('Analyse your offer')
  await noOverflow(390)
  await capture('mobile-analyse')
  await send('Page.navigate', { url: site + '/compare' })
  await has('Compare offers')
  await noOverflow(390)
  await capture('mobile-compare')
  assert.ok(!requests.some((url) => url.includes('supabase')))
  assert.deepEqual(exceptions, [])
  assert.deepEqual(errors, [])
  console.log('Account-free routes, analysis, exports, Company Check, comparison, mobile widths and console passed.')
  await Promise.race([send('Browser.close'), delay(500)]).catch(() => {})
} finally {
  socket?.close()
  await Promise.all(children.map(stop))
  await rm(profile, { recursive: true, force: true, maxRetries: 4, retryDelay: 200 }).catch(error => { if (error.code !== 'EBUSY' && error.code !== 'EPERM') throw error })
}
