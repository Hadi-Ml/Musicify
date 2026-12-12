/**
 * Text helpers shared by the share poster and filename handling.
 *
 * The stem mirrors `apps.catalog.exports.download_basename` so a poster sits
 * next to the MP3/LRC pair with the same readable name.
 */

const UNSAFE_FILENAME = /[\\/:*?"<>|]+/g
const METADATA_LINE = /^\s*\[(?:al|ar|au|by|id|length|offset|re|ti|tool|ve):/i
const WORD_STAMP = /<\d{1,3}:\d{2}(?:[.:]\d{1,3})?>/g
const LINE_STAMP = /\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\]/g

export function fileStem(title: string, artist?: string | null): string {
  const raw = artist ? `${artist} - ${title}` : title
  const cleaned = raw
    .replace(UNSAFE_FILENAME, ' ')
    .replace(/\s+/g, ' ')
    .replace(/^[ .]+|[ .]+$/g, '')
  return (cleaned || 'Musicify track').slice(0, 180)
}

/** First real lyric line, with LRC timestamps and metadata stripped. */
export function firstLyricLine(content: string | null | undefined): string {
  if (!content) return ''
  for (const rawLine of content.split(/\r?\n/)) {
    const trimmed = rawLine.trim()
    if (!trimmed || METADATA_LINE.test(trimmed)) continue
    const text = trimmed.replace(WORD_STAMP, '').replace(LINE_STAMP, '').trim()
    if (!text) continue
    if (/^\[[^\]]+\]$/.test(text)) continue // bare section marker
    return text
  }
  return ''
}
