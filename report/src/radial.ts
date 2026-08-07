/** Deterministic radial layout for paths (coords=radial_v1). */

function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export function pathToXY(
  path: string,
  cx: number,
  cy: number,
  radius: number
): { x: number; y: number } {
  const parts = path.split("/").filter(Boolean);
  const depth = Math.min(parts.length, 6);
  const ang = (hash(path) % 3600) / 3600 * Math.PI * 2;
  const r = radius * (0.15 + 0.12 * depth);
  return {
    x: cx + Math.cos(ang) * r,
    y: cy + Math.sin(ang) * r,
  };
}
