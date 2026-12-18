import { beforeEach, describe, expect, it, vi } from 'vitest';
import { clearTrial, readTrial, saveTrial, saveTrialTarget, takeTrialTarget } from './trial';

describe('trial picks', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.useRealTimers();
  });

  it('keeps titles or a preset, and forgets them after a week', () => {
    expect(readTrial()).toBeNull();
    saveTrial({ ids: [1, 2, 3] });
    expect(readTrial()).toEqual({ ids: [1, 2, 3], preset: null });
    saveTrial({ preset: 'anime' });
    expect(readTrial()).toEqual({ ids: [], preset: 'anime' });
    vi.useFakeTimers();
    vi.setSystemTime(Date.now() + 8 * 24 * 3600 * 1000);
    expect(readTrial()).toBeNull();
    vi.useRealTimers();
  });

  it('survives a damaged value', () => {
    localStorage.setItem('trial', '{oops');
    expect(readTrial()).toBeNull();
    localStorage.setItem('trial', JSON.stringify({ ids: 'x', at: Date.now() }));
    expect(readTrial()).toBeNull();
  });

  it('gives the wanted title once, and only a page of the player', () => {
    saveTrialTarget('/watch/12?season=1&episode=2');
    expect(takeTrialTarget()).toBe('/watch/12?season=1&episode=2');
    expect(takeTrialTarget()).toBe('/');
    saveTrialTarget('//evil.test/watch/1');
    expect(takeTrialTarget()).toBe('/');
    saveTrialTarget('/watch/12');
    clearTrial();
    expect(takeTrialTarget()).toBe('/');
  });
});
