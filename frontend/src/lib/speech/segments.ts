import type { SpokenWord } from './engine';

export interface SpokenSegment {
  start: number;
  end: number;
  text: string;
}

const LONGEST_SECONDS = 20;
const PAUSE_SECONDS = 1;

/** Lines for the transcript: one sentence each, cut earlier by a pause or when it goes on for long. */
export function toSegments(words: SpokenWord[]): SpokenSegment[] {
  const segments: SpokenSegment[] = [];
  let ended = true;
  for (const word of words) {
    const text = word.text.trim();
    if (!text) continue;
    const current = segments.at(-1);
    if (!current || ended || word.start - current.end > PAUSE_SECONDS || word.end - current.start > LONGEST_SECONDS) {
      segments.push({ start: word.start, end: word.end, text });
    } else {
      current.end = word.end;
      current.text += ` ${text}`;
    }
    ended = /[.?!…]$/.test(text);
  }
  return segments;
}
