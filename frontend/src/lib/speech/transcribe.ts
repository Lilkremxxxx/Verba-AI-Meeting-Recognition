import { audioPieces } from './audio-pieces';
import type { SpokenWord } from './engine';
import models from './models.json';
import { toSegments, type SpokenSegment } from './segments';
import type { SpeechLanguage, WorkerReply, WorkerRequest } from './speech.worker';

const SAMPLE_RATE = 16_000;

export type { SpeechLanguage };
export interface TranscribeProgress {
  step: 'model' | 'speech';
  percent: number;
}

/** Mono sound at 16 kHz, exactly as long as the piece says, so that the times do not drift over a long recording. */
async function decode(data: ArrayBuffer, seconds: number) {
  const decoded = await new OfflineAudioContext(1, 1, SAMPLE_RATE).decodeAudioData(data);
  const length = Math.round(seconds * SAMPLE_RATE);
  const samples = new Float32Array(length);
  const skip = decoded.length - length;
  for (let channel = 0; channel < decoded.numberOfChannels; channel += 1) {
    const from = decoded.getChannelData(channel);
    for (let index = Math.max(0, -skip); index < length; index += 1) {
      samples[index] += from[index + skip] / decoded.numberOfChannels;
    }
  }
  return samples;
}

/** Recognises a recording on this device. The signal stops it. */
export async function transcribeOnDevice(
  file: Blob, language: SpeechLanguage, onProgress: (progress: TranscribeProgress) => void, signal: AbortSignal,
): Promise<SpokenSegment[]> {
  const worker = new Worker(new URL('./speech.worker.ts', import.meta.url), { type: 'module' });
  const modelBytes = models.files[language].bytes + models.files.vad.bytes;
  const ask = (request: WorkerRequest, transfer: Transferable[] = []) => new Promise<SpokenWord[]>((resolve, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason), { once: true });
    worker.onerror = (event) => reject(new Error(event.message || 'The speech worker did not start'));
    worker.onmessage = ({ data: reply }: MessageEvent<WorkerReply>) => {
      if (reply.type === 'progress') onProgress({ step: 'model', percent: Math.floor((reply.loaded / modelBytes) * 100) });
      else if (reply.type === 'words') resolve(reply.words);
      else reject(new Error(reply.message));
    };
    worker.postMessage(request, transfer);
  });

  try {
    signal.throwIfAborted();
    await ask({ language });
    const words: SpokenWord[] = [];
    for await (const piece of audioPieces(file)) {
      signal.throwIfAborted();
      const samples = await decode(piece.data, piece.seconds);
      words.push(...await ask({ samples }, [samples.buffer]));
      onProgress({ step: 'speech', percent: Math.floor(piece.progress * 100) });
    }
    words.push(...await ask('finish'));
    return toSegments(words);
  } finally {
    worker.terminate();
  }
}
