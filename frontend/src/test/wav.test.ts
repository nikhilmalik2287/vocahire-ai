import { concat, encodeWav, resample } from "@/audio/wav";

describe("wav encoding", () => {
  it("writes a valid 16-bit mono RIFF header", () => {
    const buf = encodeWav(new Float32Array([0, 0.5, -0.5, 1]), 16000);
    const v = new DataView(buf);
    const str = (o: number) => String.fromCharCode(...new Uint8Array(buf, o, 4));
    expect(str(0)).toBe("RIFF");
    expect(str(8)).toBe("WAVE");
    expect(v.getUint16(22, true)).toBe(1);
    expect(v.getUint32(24, true)).toBe(16000);
    expect(v.getUint16(34, true)).toBe(16);
    expect(v.getUint32(40, true)).toBe(8);
    expect(v.getInt16(44 + 6, true)).toBe(32767);
    expect(buf.byteLength).toBe(52);
  });
  it("resamples 48k to 16k", () => {
    expect(resample(new Float32Array(48000), 48000, 16000).length).toBe(16000);
  });
  it("concatenates chunks", () => {
    expect(Array.from(concat([new Float32Array([1, 2]), new Float32Array([3])]))).toEqual([1, 2, 3]);
  });
});
