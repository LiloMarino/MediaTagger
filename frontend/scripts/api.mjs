// Gera shared/api/schema.d.ts a partir do OpenAPI do app Python.
// `node scripts/api.mjs` grava o arquivo; com `--check`, falha se o versionado estiver defasado.
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

const webDir = path.resolve(import.meta.dirname, '..')
const repoDir = path.resolve(webDir, '..')
const schemaPath = path.join(webDir, 'shared', 'api', 'schema.d.ts')
const check = process.argv.includes('--check')

const workDir = mkdtempSync(path.join(tmpdir(), 'mediatagger-api-'))
const openapiPath = path.join(workDir, 'openapi.json')
const generatedPath = path.join(workDir, 'schema.d.ts')

try {
  execFileSync('uv', ['run', 'python', '-m', 'backend.openapi', openapiPath], {
    cwd: repoDir,
    stdio: 'inherit',
    shell: process.platform === 'win32',
  })
  execFileSync(
    process.execPath,
    [
      path.join(webDir, 'node_modules', 'openapi-typescript', 'bin', 'cli.js'),
      openapiPath,
      '-o',
      generatedPath,
    ],
    { cwd: webDir, stdio: 'inherit' },
  )

  const generated = readFileSync(generatedPath, 'utf8').replaceAll('\r\n', '\n')
  if (!check) {
    writeFileSync(schemaPath, generated)
    console.log(`Tipos da API gravados em ${path.relative(repoDir, schemaPath)}`)
  } else {
    const current = readFileSync(schemaPath, 'utf8').replaceAll('\r\n', '\n')
    if (current !== generated) {
      console.error('shared/api/schema.d.ts está defasado: rode `pnpm api` e inclua o resultado.')
      process.exitCode = 1
    }
  }
} finally {
  rmSync(workDir, { recursive: true, force: true })
}
