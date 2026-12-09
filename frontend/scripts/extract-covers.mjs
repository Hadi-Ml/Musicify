#!/usr/bin/env node
/**
 * Extract the embedded cover art from the local reference MP3s into
 * `samples/covers/`. The files are dev-only (the whole `samples/` tree is
 * git-ignored except the licence-clean demo), matching the audio rule.
 *
 * Usage: npm run covers
 */
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const frontendDir = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const repoRoot = resolve(frontendDir, '..')
const samplesDir = resolve(repoRoot, 'samples')
const coversDir = resolve(samplesDir, 'covers')

const tracks = [
  ['wonderland', '1_1 - WONDERLAND - Neoni (320).mp3'],
  ['kingdom-of-cards', '1_1 - Kingdom Of Cards - Bad Omens (320).mp3'],
  ['said-done', '1_8 - Said  Done - Bad Omens (320).mp3'],
]

mkdirSync(coversDir, { recursive: true })

for (const [id, file] of tracks) {
  const input = resolve(samplesDir, file)
  const output = resolve(coversDir, `${id}.jpg`)

  if (!existsSync(input)) {
    console.warn(`skip ${id}: missing ${file}`)
    continue
  }

  try {
    execFileSync(
      'ffmpeg',
      ['-y', '-v', 'error', '-i', input, '-map', '0:v:0', '-frames:v', '1', '-q:v', '2', output],
      { stdio: 'inherit' },
    )
    console.log(`cover ${id} -> ${output}`)
  } catch {
    console.warn(`skip ${id}: ffmpeg could not extract embedded artwork`)
  }
}
