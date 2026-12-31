import { describe, it, expect } from "vitest";

import { summarizeTranscript } from "./summarize";
import type { TranscriptSegment } from "@/types/meeting";

const segment = (text: string): TranscriptSegment => ({ start: 0, end: 1, speaker: "A", text });

describe("summarizeTranscript", () => {
  it("returns a placeholder for an empty transcript", () => {
    expect(summarizeTranscript([])).toEqual({
      executiveSummary: "Chua co transcript nen chua the tom tat.",
      keyHighlights: [],
      actionItems: [],
    });
  });

  it("builds the summary from the first two segments and the last one", () => {
    const segments = ["Một", "Hai", "Ba", "Bốn"].map(segment);
    expect(summarizeTranscript(segments).executiveSummary).toBe("Một Hai Bốn");
  });

  it("picks up Vietnamese action phrases despite the accents", () => {
    const result = summarizeTranscript([segment("Xin chào"), segment("Anh Nam phụ trách báo cáo")]);
    expect(result.actionItems.map((item) => item.text)).toEqual(["Anh Nam phụ trách báo cáo"]);
  });
});
