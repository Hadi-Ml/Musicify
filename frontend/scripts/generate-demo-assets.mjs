#!/usr/bin/env node
/**
 * Generates the license-clean word-synced demo used to exercise enhanced LRC.
 *
 * Each word is synthesised separately with espeak-ng, so its exact start time
 * is known. The script writes `samples/demo/word-sync.mp3` and a matching
 * enhanced-LRC file. It is a one-off asset generator, not runtime lyric code.
 *
 * Usage: node scripts/generate-demo-assets.mjs
 */
import { execFileSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const LINES = [
  'Musicify brings the lyrics close to you',
  'Watch every word light up on cue',
  'Tap a line to fix the timing',
  'Now the song and the text are aligning',
]

const LEAD_IN_MS = 1200
const WORD_GAP_MS = 90
const LINE_GAP_MS = 380
const TRAIL_MS = 1600
const RATE_WPM = 132

const root = fileURLToPath(new URL('../..', import.meta.url))
const outDir = join(root, 'samples', 'demo')
const workDir = mkdtempSync(join(tmpdir(), 'musicify-demo-'))
const outMp3 = join(outDir, 'word-sync.mp3')
const outLrc = join(outDir, 'word-sync.lrc')

function run(command, args) {
  return execFileSync(command, args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] })
}

function durationMs(file) {
  const output = run('ffprobe', [
    '-v',
    'error',
    '-show_entries',
    'format=duration',
    '-of',
    'default=noprint_wrappers=1:nokey=1',
    file,
  ])
  return Math.round(Number.parseFloat(output) * 1000)
}

function centisecond(value) {
  return Math.round(value / 10) * 10
}

function timestamp(ms) {
  const value = Math.max(0, centisecond(ms))
  const totalSeconds = Math.floor(value / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  const centis = Math.floor((value % 1000) / 10)
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}.${String(
    centis,
  ).padStart(2, '0')}`
}

mkdirSync(outDir, { recursive: true })

const words = []
let cursor = LEAD_IN_MS

for (const [lineIndex, line] of LINES.entries()) {
  const tokens = line.split(/\s+/)
  for (const [wordIndex, token] of tokens.entries()) {
    const wav = join(workDir, `w-${lineIndex}-${wordIndex}.wav`)
    run('espeak-ng', ['-v', 'en-us', '-s', String(RATE_WPM), '-w', wav, token])
    const startMs = centisecond(cursor)
    const lengthMs = durationMs(wav)
    words.push({ lineIndex, token, wav, startMs, lengthMs })
    cursor = startMs + lengthMs + WORD_GAP_MS
  }
  cursor += LINE_GAP_MS - WORD_GAP_MS
}

const totalMs = centisecond(cursor + TRAIL_MS)
const totalSeconds = (totalMs / 1000).toFixed(3)

const inputs = words.flatMap((word) => ['-i', word.wav])
const delays = words.map(
  (word, index) =>
    `[${index}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=mono,adelay=${word.startMs}|${word.startMs}[a${index}]`,
)
const mixInputs = words.map((_, index) => `[a${index}]`).join('')
const filter = [
  ...delays,
  `${mixInputs}amix=inputs=${words.length}:duration=longest:normalize=0,` +
    `apad=whole_dur=${totalSeconds},pan=stereo|c0=c0|c1=c0[out]`,
].join(';')

console.log('Synthesising', words.length, 'words…')
run('ffmpeg', [
  '-y',
  ...inputs,
  '-filter_complex',
  filter,
  '-map',
  '[out]',
  '-c:a',
  'libmp3lame',
  '-b:a',
  '192k',
  outMp3,
])

const lrcLines = []
for (const lineIndex of LINES.keys()) {
  const lineWords = words.filter((word) => word.lineIndex === lineIndex)
  const first = lineWords[0]
  if (!first) continue
  const text = lineWords.map((word) => `<${timestamp(word.startMs)}>${word.token} `).join('')
  lrcLines.push(`[${timestamp(first.startMs)}]${text.trimEnd()}`)
}

const header = ['[ti:Word Sync Demo]', '[ar:Musicify Phase 1]', '[al:License-clean demo]']
writeFileSync(outLrc, `${[...header, ...lrcLines].join('\n')}\n`, 'utf8')

console.log(`Wrote ${outMp3}`)
console.log(`Wrote ${outLrc}`)
console.log(`Duration: ${(totalMs / 1000).toFixed(2)}s`)

rmSync(workDir, { recursive: true, force: true })
