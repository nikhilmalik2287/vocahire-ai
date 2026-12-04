import { fmtClock, fmtScore, scoreTone, newTurnId } from "@/lib/utils";

describe("utils", () => {
  it("formats clocks and scores", () => {
    expect(fmtClock(125)).toBe("02:05");
    expect(fmtScore(7.25)).toBe("7.3");
    expect(fmtScore(null)).toBe("—");
  });
  it("maps scores to rubric bands", () => {
    expect(scoreTone(8)).toBe("text-success");
    expect(scoreTone(5)).toBe("text-warning");
    expect(scoreTone(2)).toBe("text-destructive");
  });
  it("creates unique turn ids", () => {
    expect(newTurnId()).not.toBe(newTurnId());
  });
});
