import { describe, expect, it } from 'vitest';
import { feedItems } from './feedItems';

const row = (type, ...ids) => ({ row_type: type, items: ids.map((id) => ({ id })) });

describe('feedItems', () => {
  it('takes the rows in turn, each title once', () => {
    const out = feedItems([row('a', 1, 2, 3), row('b', 4, 1), row('c', 5)]);
    expect(out.map((x) => x.item.id)).toEqual([1, 4, 5, 2, 3]);
    expect(out[1].row.row_type).toBe('b');
  });

  it('stops at the maximum', () => {
    expect(feedItems([row('a', 1, 2, 3), row('b', 4, 5, 6)], 4)).toHaveLength(4);
    expect(feedItems([])).toEqual([]);
  });
});
