import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { createReadStream } from 'node:fs'
import { mkdtemp, readFile, rm, stat } from 'node:fs/promises'
import http from 'node:http'
import https from 'node:https'
import { tmpdir } from 'node:os'
import { extname, join, resolve, sep } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'

// This is a local HTTPS integration test with a temporary self-signed cert.
// The browser ignores that local cert; production TLS validation is unaffected.
const root = resolve(import.meta.dirname, '../..')
const frontend = join(root, 'frontend')
const backend = join(root, 'backend')
const dist = join(frontend, 'dist')
const apiOrigin = 'https://127.0.0.1:8443'
const siteOrigin = 'https://127.0.0.1:4443'
const openssl = 'C:/Program Files/Git/usr/bin/openssl.exe'
const temporary = await mkdtemp(join(tmpdir(), 'offerlens-production-smoke-'))
const cert = join(temporary, 'cert.pem')
const key = join(temporary, 'key.pem')
let worker
let apiServer
let siteServer

function run(command, args, options = {}) {
  const result = spawnSync(command, args, { cwd: frontend, stdio: 'inherit', ...options })
  if (result.error) throw result.error
  if (result.status !== 0) throw new Error(`${command} exited ${result.status}`)
}

async function listen(server, port) {
  await new Promise((done, reject) => server.once('error', reject).listen(port, '127.0.0.1', done))
}

async function close(server) {
  if (!server) return
  const closed = new Promise((done) => server.close(done))
  server.closeAllConnections()
  await closed
}

async function waitForBackend() {
  for (let attempt = 0; attempt < 200; attempt++) {
    if (worker.exitCode !== null) throw new Error('Production API worker exited during startup')
    try {
      if ((await fetch('http://127.0.0.1:8001/health')).ok) return
    } catch { /* still starting */ }
    await delay(100)
  }
  throw new Error('Production API worker did not become healthy')
}

function proxy(request, response) {
  const upstream = http.request({
    hostname: '127.0.0.1', port: 8001, path: request.url, method: request.method,
    headers: request.headers,
  }, (result) => {
    response.writeHead(result.statusCode ?? 502, result.headers)
    result.pipe(response)
  })
  upstream.on('error', () => { response.writeHead(502); response.end('API unavailable') })
  request.pipe(upstream)
}

const mime = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.svg': 'image/svg+xml',
  '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8',
}

async function staticPage(request, response) {
  const pathname = new URL(request.url ?? '/', siteOrigin).pathname
  const target = resolve(dist, '.' + pathname)
  const safe = target === dist || target.startsWith(dist + sep)
  if (!safe) { response.writeHead(400); response.end(); return }
  const file = await stat(target).then((info) => info.isFile() ? target : null).catch(() => null)
  const selected = file ?? join(dist, 'index.html')
  response.writeHead(200, {
    'Content-Type': mime[extname(selected)] ?? 'application/octet-stream',
    'Cache-Control': file ? 'public, max-age=3600' : 'no-store',
  })
  createReadStream(selected).pipe(response)
}

try {
  run(openssl, ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', cert,
    '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=IP:127.0.0.1,DNS:localhost'],
  { stdio: 'ignore' })
  run(process.env.ComSpec ?? 'C:/Windows/System32/cmd.exe', ['/d', '/s', '/c', 'npm.cmd run build'], {
    env: { ...process.env, VITE_API_BASE_URL: apiOrigin },
  })
  worker = spawn(join(backend, '.venv', 'Scripts', 'python.exe'), [
    '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8001',
    '--workers', '1', '--no-access-log', '--no-proxy-headers',
  ], {
    cwd: backend, stdio: 'ignore', windowsHide: true,
    env: { ...process.env, APP_ENV: 'production', CORS_ORIGINS: JSON.stringify([siteOrigin]), ML_ENABLED: 'true' },
  })
  worker.unref()
  await waitForBackend()
  const tls = { cert: await readFile(cert), key: await readFile(key) }
  apiServer = https.createServer(tls, proxy)
  siteServer = https.createServer(tls, (request, response) => { void staticPage(request, response) })
  await listen(apiServer, 8443)
  await listen(siteServer, 4443)

  const browser = spawn(process.execPath, [join(frontend, 'scripts', 'browser-release-smoke.mjs')], {
    cwd: frontend, stdio: 'inherit', windowsHide: true,
    env: {
      ...process.env,
      NODE_EXTRA_CA_CERTS: cert,
      OFFERLENS_SITE_URL: siteOrigin,
      OFFERLENS_HEALTH_URL: apiOrigin + '/health',
      OFFERLENS_LOCAL_SELF_SIGNED: '1',
      OFFERLENS_SCREENSHOT_DIR: join(root, 'screenshots', 'phase10c-production'),
    },
  })
  const browserExit = await new Promise((done, reject) => {
    browser.once('error', reject)
    browser.once('exit', done)
  })
  browser.unref()
  assert.equal(browserExit, 0, 'Production browser regression failed')
  console.log('Production build, HTTPS API proxy, production CORS and browser integration passed.')
} finally {
  await Promise.all([close(siteServer), close(apiServer)])
  if (worker?.pid && worker.exitCode === null) {
    spawnSync('taskkill.exe', ['/PID', String(worker.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true })
  }
  const safe = resolve(temporary).startsWith(resolve(tmpdir()) + sep)
  if (safe) await rm(temporary, { recursive: true, force: true })
}
