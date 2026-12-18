/** The trial's rows as one list for the phone feed: each title once, the rows taken in turn. */
export function feedItems(rows, max = 40) {
  const queues = rows.map((row) => row.items.map((item) => ({ item, row })));
  const longest = Math.max(0, ...queues.map((q) => q.length));
  const seen = new Set();
  const out = [];
  for (let i = 0; i < longest; i += 1) {
    for (const q of queues) {
      if (i >= q.length || seen.has(q[i].item.id)) continue;
      if (out.length >= max) return out;
      seen.add(q[i].item.id);
      out.push(q[i]);
    }
  }
  return out;
}
