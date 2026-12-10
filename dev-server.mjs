import { spawn } from 'node:child_process'
import process from 'node:process'

const python = process.env.PYTHON || 'python3'
const backend = spawn(python, ['-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', '8001'], {
  stdio: 'inherit',
  env: process.env,
})

const vite = spawn(process.execPath, ['node_modules/vite/bin/vite.js'], {
  stdio: 'inherit',
  env: process.env,
})

function shutdown() {
  if (!backend.killed) backend.kill('SIGTERM')
  if (!vite.killed) vite.kill('SIGTERM')
}

process.on('SIGINT', shutdown)
process.on('SIGTERM', shutdown)
backend.on('error', () => {})
vite.on('error', shutdown)
vite.on('exit', (code) => {
  shutdown()
  process.exit(code ?? 0)
})
