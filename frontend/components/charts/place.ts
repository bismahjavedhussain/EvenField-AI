// Direct labels for a scatter whose points can cluster (the plans on Compare's frontier differ by farm). Each label takes
// the best of a few positions: beside its point (its hand placement first, stepping up or down), beside it on the other
// side, or above or below it with the label's end just past the point. A position must stay inside the chart and off the
// points, the obstacles and the other labels, and it should read as its own point's label: the label's attached end
// near its point and clearly nearer it than any other, and no other point just above or below the label. Where no
// position does, the label takes the nearest open one and a leader line runs to its point.
//
// The strong label (paired with its point by colour and weight) is tried at each of its few best positions; for each,
// the other labels are placed, those with the least room first, then re-placed in turn until none moves. The
// arrangement with the lowest total cost wins.

export type Box = { x0: number; x1: number; y0: number; y1: number };
export type Anchor = "start" | "end";
export type PointLabel = {
  id: string;
  px: number;
  py: number;
  /** the point's radius */
  r: number;
  /** the label's estimated width */
  width: number;
  /** the hand placement, relative to the point */
  dx: number;
  dy: number;
  anchor: Anchor;
  /** paired with its point by colour and weight, so it only has to stay close to it */
  strong?: boolean;
};
export type Placed = { x: number; y: number; anchor: Anchor; leader: [number, number, number, number] | null };

const STEPS = [0, 14, -14, 28, -28, 42, -42];

const gap = (b: Box, px: number, py: number) => Math.hypot(Math.max(b.x0 - px, 0, px - b.x1), Math.max(b.y0 - py, 0, py - b.y1));
const area = (a: Box, list: Box[]) =>
  list.reduce((s, b) => s + Math.max(0, Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0)) * Math.max(0, Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0)), 0);
const segDist = ([ax, ay, bx, by]: number[], px: number, py: number) => {
  const [dx, dy] = [bx - ax, by - ay];
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(ax + t * dx - px, ay + t * dy - py);
};
// labels keep a few pixels from each other
const pad = (b: Box): Box => ({ x0: b.x0 - 3, x1: b.x1 + 3, y0: b.y0 - 2, y1: b.y1 + 2 });

export function placeLabels(items: PointLabel[], bounds: Box, obstacles: Box[]): Record<string, Placed> {
  const fixed = [...items.map((q) => ({ x0: q.px - q.r - 3, x1: q.px + q.r + 3, y0: q.py - q.r - 3, y1: q.py + q.r + 3 })), ...obstacles];
  const options = items.map((q) => {
    const flip: Anchor = q.anchor === "start" ? "end" : "start";
    const others = items.filter((o) => o.id !== q.id);
    // above and below: the text's box (baseline - 11 to baseline + 3) clear of the point by 3 px, then a row further
    const over = [-(q.r + 6), q.r + 14, -(q.r + 20), q.r + 28, -(q.r + 34), q.r + 42];
    const spots = [
      ...STEPS.map((o) => ({ lx: q.px + q.dx, ly: q.py + q.dy + o, anchor: q.anchor, cost: Math.abs(o) })),
      ...STEPS.map((o) => ({ lx: q.px - q.dx, ly: q.py + q.dy + o, anchor: flip, cost: 20 + Math.abs(o) })),
      ...(["end", "start"] as const).flatMap((anchor) => over.map((o, i) => ({ lx: q.px + (anchor === "end" ? 10 : -10), ly: q.py + o, anchor, cost: 18 + 14 * (i >> 1) }))),
    ];
    return spots.map((s) => {
      const box: Box = s.anchor === "start" ? { x0: s.lx, x1: s.lx + q.width, y0: s.ly - 11, y1: s.ly + 3 } : { x0: s.lx - q.width, x1: s.lx, y0: s.ly - 11, y1: s.ly + 3 };
      // the label's first 24 px from its anchor: the part a reader pairs with a point
      const end: Box = s.anchor === "start" ? { ...box, x1: Math.min(box.x1, s.lx + 24) } : { ...box, x0: Math.max(box.x0, s.lx - 24) };
      const own = gap(end, q.px, q.py);
      const margin = Math.min(Infinity, ...others.map((o) => gap(end, o.px, o.py))) - own;
      const under = others.some((o) => o.px > box.x0 - 4 && o.px < box.x1 + 4 && o.py > box.y0 - 10 && o.py < box.y1 + 10);
      const reads = q.strong ? own <= q.r + 10 : own <= 20 && margin >= 6 && !under;
      const [ax, ay] = [s.anchor === "start" ? box.x0 - 2 : box.x1 + 2, s.ly - 4];
      const d = Math.hypot(ax - q.px, ay - q.py);
      const leader: Placed["leader"] = reads || d < q.r + 6 ? null : [ax, ay, q.px + ((ax - q.px) / d) * (q.r + 2), q.py + ((ay - q.py) / d) * (q.r + 2)];
      const crosses = leader ? others.some((o) => segDist(leader, o.px, o.py) < o.r + 3) : false;
      // a leader is the fallback, and a poor one when another point sits by the label's attached end
      const score = s.cost + (reads ? (q.strong ? 0 : 0.5 * Math.max(0, 20 - margin)) : 40 + 0.5 * own + 6 * Math.max(0, 6 - margin) + (crosses ? 200 : 0));
      const inside = box.x0 >= bounds.x0 && box.x1 <= bounds.x1 && box.y0 >= bounds.y0 && box.y1 <= bounds.y1;
      return { x: s.lx, y: s.ly, anchor: s.anchor, box, leader, score, inside, reads };
    });
  });
  type Option = (typeof options)[number][number];
  const pools = options.map((list) => (list.some((c) => c.inside) ? list.filter((c) => c.inside) : list));
  const cost = (c: Option, i: number, chosen: (Option | undefined)[]) => c.score + 1000 * area(c.box, [...fixed, ...chosen.flatMap((o, j) => (o && j !== i ? [pad(o.box)] : []))]);
  const best = (i: number, chosen: (Option | undefined)[]) => pools[i].reduce((a, c) => (cost(c, i, chosen) < cost(a, i, chosen) ? c : a));
  // the labels with the least room first, so that a label with room to spare does not take the only spot another has
  const room = pools.map((list) => list.filter((c) => c.reads && area(c.box, fixed) === 0).length);
  const order = items.map((_, i) => i).sort((a, b) => room[a] - room[b] || a - b);
  const arrange = (pinned: Map<number, Option>) => {
    const chosen: (Option | undefined)[] = items.map((_, i) => pinned.get(i));
    for (const i of order) chosen[i] ??= best(i, chosen);
    for (let pass = 0; pass < 3; pass++) {
      let moved = false;
      for (const i of order) {
        if (pinned.has(i)) continue;
        const c = best(i, chosen);
        if (c !== chosen[i]) [chosen[i], moved] = [c, true];
      }
      if (!moved) break;
    }
    return { chosen, total: chosen.reduce((s, c, i) => s + cost(c!, i, chosen), 0) };
  };
  const strong = items.findIndex((q) => q.strong);
  const tries =
    strong < 0
      ? [arrange(new Map())]
      : [...pools[strong]]
          .sort((a, b) => cost(a, strong, []) - cost(b, strong, []))
          .slice(0, 6)
          .map((c) => arrange(new Map([[strong, c]])));
  const { chosen } = tries.reduce((a, b) => (b.total < a.total ? b : a));
  return Object.fromEntries(
    items.map((q, i) => {
      const c = chosen[i]!;
      return [q.id, { x: c.x, y: c.y, anchor: c.anchor, leader: c.leader }];
    }),
  );
}
