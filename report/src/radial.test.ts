import { describe, expect, it } from "vitest";
import { pathToXY } from "./radial";

describe("pathToXY", () => {
  it("is deterministic", () => {
    const a = pathToXY("src/a.py", 100, 100, 50);
    const b = pathToXY("src/a.py", 100, 100, 50);
    expect(a).toEqual(b);
  });

  it("varies by path", () => {
    const a = pathToXY("src/a.py", 100, 100, 50);
    const b = pathToXY("src/b.py", 100, 100, 50);
    expect(a.x !== b.x || a.y !== b.y).toBe(true);
  });
});
