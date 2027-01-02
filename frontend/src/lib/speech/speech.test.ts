// The Blob of jsdom cannot be read.
import { Blob as NodeBlob } from "node:buffer";

import { describe, expect, it } from "vitest";

import { audioPieces, type AudioPiece } from "./audio-pieces";
import { toSegments } from "./segments";

async function collect(parts: Uint8Array[]) {
  const pieces: AudioPiece[] = [];
  for await (const piece of audioPieces(new NodeBlob(parts) as unknown as Blob)) pieces.push(piece);
  return pieces;
}

const total = (pieces: AudioPiece[]) => pieces.reduce((sum, piece) => sum + piece.seconds, 0);

// MPEG 1 layer III at 128 kbit/s and 48 kHz: 384 bytes and 24 ms a frame. The number tells the frames apart.
const FRAME = 384;
const frame = (number: number) => {
  const bytes = new Uint8Array(FRAME);
  bytes.set([0xff, 0xfb, 0x94, 0x00]);
  new DataView(bytes.buffer).setUint32(36, number);
  return bytes;
};
const numberAt = (data: ArrayBuffer, index: number) => new DataView(data).getUint32(index * FRAME + 36);

describe("audioPieces", () => {
  it("cuts an MP3 between frames and repeats only the ten before each cut", async () => {
    const tag = new Uint8Array(10 + 200);
    tag.set([0x49, 0x44, 0x33, 4, 0, 0, 0, 0, 1, 72]); // ID3, 200 bytes
    const info = frame(0);
    info.set(new TextEncoder().encode("Info"), 36);
    const frames = Array.from({ length: 6_000 }, (_, index) => frame(index + 1));
    const pieces = await collect([tag, info, ...frames, new Uint8Array(128).fill(0x54)]);

    expect(total(pieces)).toBeCloseTo(6_000 * 0.024, 6);
    expect(pieces).toHaveLength(3);
    expect(numberAt(pieces[0].data, 0)).toBe(1);
    const inFirst = pieces[0].data.byteLength / FRAME;
    expect(numberAt(pieces[1].data, 0)).toBe(inFirst - 9);
    expect(numberAt(pieces[1].data, 10)).toBe(inFirst + 1);
    expect(pieces[2].progress).toBe(1);
  });

  it("finds the next frame after damaged bytes", async () => {
    const frames = [frame(1), frame(2), new Uint8Array(77).fill(0xff), frame(3), frame(4)];
    expect(total(await collect(frames))).toBeCloseTo(4 * 0.024, 6);
  });

  it.each([["the real size", 160_000 * 2], ["no size, as after a crash", 0], ["a size past the end", 0xffffffff]])(
    "cuts a WAV into files of their own, with %s",
    async (_, dataSize) => {
      const header = new Uint8Array(44 + 10);
      const view = new DataView(header.buffer);
      const put = (at: number, text: string) => header.set(new TextEncoder().encode(text), at);
      put(0, "RIFF"); put(8, "WAVE"); put(12, "LIST");
      view.setUint32(16, 1, true); // one byte, and one to make it even
      put(22, "fmt ");
      view.setUint32(26, 16, true);
      view.setUint16(30, 1, true);
      view.setUint16(32, 1, true);
      view.setUint32(34, 1_000, true); // 1 kHz, 16 bit
      view.setUint32(38, 2_000, true);
      view.setUint16(42, 2, true);
      view.setUint16(44, 16, true);
      put(46, "data");
      view.setUint32(50, dataSize, true);
      const pieces = await collect([header, new Uint8Array(160_000 * 2)]);

      expect(pieces.map(({ seconds }) => seconds)).toEqual([60, 60, 40]);
      const last = new DataView(pieces[2].data);
      expect(last.getUint32(4, true)).toBe(last.byteLength - 8);
      expect(last.getUint32(40, true)).toBe(40 * 2_000);
    },
  );

  it("yields nothing for bytes that are not sound", async () => {
    expect(await collect([new Uint8Array(5_000)])).toEqual([]);
  });
});

describe("toSegments", () => {
  const word = (text: string, start: number, end = start + 0.4) => ({ text, start, end });

  it("starts a line after a sentence and after a pause", () => {
    expect(toSegments([word("Xin", 0), word("chào.", 0.5), word("Ta", 1), word("họp", 3), word(" ", 3.5)])).toEqual([
      { start: 0, end: 0.9, text: "Xin chào." },
      { start: 1, end: 1.4, text: "Ta" },
      { start: 3, end: 3.4, text: "họp" },
    ]);
  });

  it("cuts a line that goes on for more than 20 seconds", () => {
    const lines = toSegments(Array.from({ length: 100 }, (_, index) => word("a", index * 0.5)));
    expect(Math.max(...lines.map(({ start, end }) => end - start))).toBeLessThanOrEqual(20);
    expect(lines.length).toBe(3);
  });
});
