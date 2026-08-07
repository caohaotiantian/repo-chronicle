/** Squarified treemap layout for module weights. */

export type TreemapItem = {
  id: string;
  weight: number;
  delta?: number;
  files?: number;
  adds?: number;
  dels?: number;
};

export type TreemapRect = TreemapItem & {
  x: number;
  y: number;
  w: number;
  h: number;
};

function worst(row: TreemapItem[], w: number): number {
  if (!row.length) return Infinity;
  const s = row.reduce((a, b) => a + b.weight, 0);
  const s2 = s * s;
  const rmax = Math.max(...row.map((r) => r.weight));
  const rmin = Math.min(...row.map((r) => r.weight));
  return Math.max((w * w * rmax) / s2, s2 / (w * w * rmin));
}

function layoutRow(
  row: TreemapItem[],
  x: number,
  y: number,
  w: number,
  h: number,
  horizontal: boolean
): TreemapRect[] {
  const s = row.reduce((a, b) => a + b.weight, 0) || 1;
  const out: TreemapRect[] = [];
  if (horizontal) {
    let cx = x;
    for (const item of row) {
      const rw = (item.weight / s) * w;
      out.push({ ...item, x: cx, y, w: rw, h });
      cx += rw;
    }
  } else {
    let cy = y;
    for (const item of row) {
      const rh = (item.weight / s) * h;
      out.push({ ...item, x, y: cy, w, h: rh });
      cy += rh;
    }
  }
  return out;
}

/** Squarify algorithm (Bruls et al.) simplified. */
export function squarify(
  items: TreemapItem[],
  x: number,
  y: number,
  w: number,
  h: number
): TreemapRect[] {
  const total = items.reduce((a, b) => a + Math.max(b.weight, 0.001), 0) || 1;
  const data = items
    .map((it) => ({ ...it, weight: Math.max(it.weight, 0.001) }))
    .sort((a, b) => b.weight - a.weight);

  const result: TreemapRect[] = [];
  let remaining = [...data];
  let cx = x;
  let cy = y;
  let cw = w;
  let ch = h;

  while (remaining.length) {
    const horizontal = cw >= ch;
    const side = horizontal ? ch : cw;
    const row: TreemapItem[] = [];
    let i = 0;
    while (i < remaining.length) {
      const next = remaining[i];
      const trial = [...row, next];
      if (!row.length || worst(trial, side) <= worst(row, side)) {
        row.push(next);
        i++;
      } else break;
    }
    remaining = remaining.slice(row.length);
    const rowSum = row.reduce((a, b) => a + b.weight, 0);
    const frac = rowSum / total;
    // recompute total of remaining+row for proportion of leftover area
    const leftWeight =
      remaining.reduce((a, b) => a + b.weight, 0) + rowSum || 1;
    const rowFrac = rowSum / leftWeight;

    if (horizontal) {
      const rh = ch * rowFrac;
      result.push(...layoutRow(row, cx, cy, cw, rh, true));
      cy += rh;
      ch -= rh;
    } else {
      const rw = cw * rowFrac;
      result.push(...layoutRow(row, cx, cy, rw, ch, false));
      cx += rw;
      cw -= rw;
    }
    // fix total for next iteration: use remaining only
    // (leftWeight already handled via rowFrac of current remaining+row)
  }

  // normalize tiny numerical drift
  return result.map((r) => ({
    ...r,
    w: Math.max(r.w, 0),
    h: Math.max(r.h, 0),
  }));
}
