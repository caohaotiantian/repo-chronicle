import { describe, expect, it } from "vitest";
import { squarify } from "./treemap";

describe("squarify", () => {
  it("fills area roughly", () => {
    const rects = squarify(
      [
        { id: "a", weight: 6 },
        { id: "b", weight: 6 },
        { id: "c", weight: 4 },
        { id: "d", weight: 2 },
      ],
      0,
      0,
      100,
      100
    );
    expect(rects.length).toBe(4);
    const area = rects.reduce((s, r) => s + r.w * r.h, 0);
    expect(area).toBeGreaterThan(9000);
    expect(area).toBeLessThanOrEqual(10000 + 1);
  });
});
