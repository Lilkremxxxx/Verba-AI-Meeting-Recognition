/**
 * Cuts a recording into pieces that can be decoded one by one. Decoding an hour in one go takes more than 1 GB.
 */

const PIECE_SECONDS = 60;
// The largest MP3 frame stream, 320 kbit/s, is 2.4 MB a minute.
const MP3_WINDOW = 2_500_000;
// A frame can hold sound data that belongs to later ones, so each piece also decodes the frames just before it.
const LEAD_FRAMES = 10;

export interface AudioPiece {
  /** A file of its own, for decodeAudioData. */
  data: ArrayBuffer;
  /** Length of the new sound. It is at the end of the decoded piece, behind what was repeated. */
  seconds: number;
  /** How much of the recording is done after this piece, from 0 to 1. */
  progress: number;
}

const KBPS_V1 = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320];
const KBPS_V2 = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160];
const RATES = [44_100, 48_000, 32_000];

const text = (bytes: Uint8Array, at: number, length: number) => String.fromCharCode(...bytes.subarray(at, at + length));

/** The MPEG layer III frame that starts here, if there is one. */
function readFrame(bytes: Uint8Array, at: number) {
  if (at + 4 > bytes.length || bytes[at] !== 0xff || (bytes[at + 1] & 0xe0) !== 0xe0) return null;
  const version = (bytes[at + 1] >> 3) & 3; // 3: MPEG 1, 2: MPEG 2, 0: MPEG 2.5
  const layer = (bytes[at + 1] >> 1) & 3;
  const kbps = (version === 3 ? KBPS_V1 : KBPS_V2)[bytes[at + 2] >> 4];
  const rate = RATES[(bytes[at + 2] >> 2) & 3];
  if (version === 1 || layer !== 1 || !kbps || !rate) return null;
  const sampleRate = version === 3 ? rate : version === 2 ? rate / 2 : rate / 4;
  const samples = version === 3 ? 1152 : 576;
  const padding = (bytes[at + 2] >> 1) & 1;
  return { size: Math.floor(((samples / 8) * kbps * 1000) / sampleRate) + padding, seconds: samples / sampleRate };
}

/** An encoder's note about the file, which takes the place of a first frame and holds no sound. */
function isInfoFrame(bytes: Uint8Array, at: number, size: number) {
  return /Xing|Info|VBRI/.test(text(bytes, at, Math.min(size, 60)));
}

async function* mp3Pieces(file: Blob): AsyncGenerator<AudioPiece> {
  const head = new Uint8Array(await file.slice(0, 10).arrayBuffer());
  let at = text(head, 0, 3) === 'ID3'
    ? 10 + ((head[6] << 21) | (head[7] << 14) | (head[8] << 7) | head[9])
    : 0;
  let lead = 0;
  let first = true;

  while (at < file.size) {
    const bytes = new Uint8Array(await file.slice(at, at + MP3_WINDOW).arrayBuffer());
    const starts: number[] = [];
    let seconds = 0;
    let end = 0;
    for (let position = 0; position < bytes.length && seconds < PIECE_SECONDS;) {
      const frame = readFrame(bytes, position);
      const next = position + (frame?.size ?? 1);
      if (!frame || next > bytes.length || (next + 4 <= bytes.length && !readFrame(bytes, next) && starts.length === 0)) {
        // Not a frame, or cut off by the end of the window. Two in a row are asked for before the first is believed.
        if (frame && next > bytes.length) break;
        position += 1;
        continue;
      }
      if (first && isInfoFrame(bytes, position, frame.size)) {
        first = false;
        position = next;
        continue;
      }
      first = false;
      starts.push(position);
      if (starts.length > lead) seconds += frame.seconds;
      position = next;
      end = next;
    }
    if (starts.length <= lead) return;
    const last = at + end >= file.size || bytes.length < MP3_WINDOW && seconds < PIECE_SECONDS;
    yield { data: bytes.slice(starts[0], end).buffer, seconds, progress: last ? 1 : (at + end) / file.size };
    if (last) return;
    lead = Math.min(LEAD_FRAMES, starts.length);
    at += starts[starts.length - lead];
  }
}

async function* wavPieces(file: Blob): AsyncGenerator<AudioPiece> {
  let format: Uint8Array | null = null;
  for (let at = 12; at + 8 <= file.size;) {
    const head = new Uint8Array(await file.slice(at, at + 8).arrayBuffer());
    const size = new DataView(head.buffer).getUint32(4, true);
    const body = at + 8;
    if (text(head, 0, 4) === 'fmt ') {
      format = new Uint8Array(await file.slice(at, body + size).arrayBuffer());
    } else if (text(head, 0, 4) === 'data') {
      if (!format) break;
      const view = new DataView(format.buffer);
      const byteRate = view.getUint32(16, true);
      const block = view.getUint16(20, true);
      if (!byteRate || !block) break;
      // A recorder that was cut off leaves a size that is 0 or too large.
      const end = size ? Math.min(body + size, file.size) : file.size;
      const step = Math.ceil((PIECE_SECONDS * byteRate) / block) * block;
      for (let from = body; from < end; from += step) {
        const to = Math.min(from + step, end);
        const sound = 12 + format.length + 8;
        const piece = new Uint8Array(sound + to - from);
        const out = new DataView(piece.buffer);
        piece.set([0x52, 0x49, 0x46, 0x46]); // RIFF
        out.setUint32(4, piece.length - 8, true);
        piece.set([0x57, 0x41, 0x56, 0x45], 8); // WAVE
        piece.set(format, 12);
        piece.set([0x64, 0x61, 0x74, 0x61], 12 + format.length); // data
        out.setUint32(16 + format.length, to - from, true);
        piece.set(new Uint8Array(await file.slice(from, to).arrayBuffer()), sound);
        yield {
          data: piece.buffer,
          seconds: (to - from) / byteRate,
          progress: to / end,
        };
      }
      return;
    }
    at = body + size + (size % 2);
  }
  throw new Error('The WAV file has no readable sound');
}

export async function* audioPieces(file: Blob): AsyncGenerator<AudioPiece> {
  const head = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  yield* text(head, 0, 4) === 'RIFF' && text(head, 8, 4) === 'WAVE' ? wavPieces(file) : mp3Pieces(file);
}
