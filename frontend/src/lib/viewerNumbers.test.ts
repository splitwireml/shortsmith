import { describe, expect, it } from 'vitest';
import { byCheckpoint, checkpointWords, latestSnapshot, nextCheckpoint } from './viewerNumbers';
import type { Snapshot } from './types';

// The contract for lib/viewerNumbers.ts (the Viewer numbers tab on a published video).
// The server checks at 1, 6, 24, 48, 72, 168 and 672 hours after publishing; a checkpoint
// can carry two rows, and the newest (higher id) wins, as models.latest_snapshot does.
//   byCheckpoint(snapshots: Snapshot[]): Snapshot[]
//     One row per checkpoint, the newest of each, lowest checkpoint first.
//   latestSnapshot(snapshots: Snapshot[]): Snapshot | null
//     The highest checkpoint's newest row; null with no rows.
//   nextCheckpoint(snapshots: Snapshot[]): number | null
//     The first checkpoint above the highest one reached (1 with no rows); null after 672.
//   checkpointWords(hours: number): string   — moved from VideoNumbers.svelte unchanged.

function snap(id: number, checkpoint_hours: number, views: number): Snapshot {
	return {
		id,
		created_at: '2026-11-29T09:00:00Z',
		video_id: 1,
		checkpoint_hours,
		views,
		likes: 0,
		comments: 0,
		avg_view_seconds: null,
		avg_view_percent: null,
		shares: null,
		subscribers_gained: null
	};
}

const CHECKPOINTS = [1, 6, 24, 48, 72, 168, 672];

describe('byCheckpoint', () => {
	it('keeps one row per checkpoint, the newest, lowest checkpoint first', () => {
		const rows = byCheckpoint([snap(5, 24, 1290), snap(2, 6, 600), snap(1, 1, 160), snap(4, 6, 610)]);
		expect(rows.map((row) => [row.checkpoint_hours, row.id])).toEqual([
			[1, 1],
			[6, 4],
			[24, 5]
		]);
	});

	it('gives an empty list for no rows', () => {
		expect(byCheckpoint([])).toEqual([]);
	});
});

describe('latestSnapshot', () => {
	it('takes the highest checkpoint, and its newest row on a tie', () => {
		expect(latestSnapshot([snap(1, 1, 160), snap(3, 72, 2310), snap(2, 72, 2290)])?.id).toBe(3);
		expect(latestSnapshot([snap(9, 6, 610), snap(1, 24, 1290)])?.id).toBe(1);
	});

	it('is null with no rows', () => {
		expect(latestSnapshot([])).toBeNull();
	});
});

describe('nextCheckpoint', () => {
	it('is the first check, an hour after publishing, before any row', () => {
		expect(nextCheckpoint([])).toBe(1);
	});

	it('walks the server checkpoints in order', () => {
		for (let i = 0; i < CHECKPOINTS.length - 1; i++) {
			const reached = CHECKPOINTS.slice(0, i + 1).map((hours, n) => snap(n + 1, hours, 100));
			expect(nextCheckpoint(reached)).toBe(CHECKPOINTS[i + 1]);
		}
	});

	it('is null after the last checkpoint', () => {
		expect(nextCheckpoint(CHECKPOINTS.map((hours, n) => snap(n + 1, hours, 100)))).toBeNull();
	});
});

describe('checkpointWords', () => {
	it('names each checkpoint in plain words', () => {
		expect(CHECKPOINTS.map(checkpointWords)).toEqual([
			'1 hour later',
			'6 hours later',
			'1 day later',
			'2 days later',
			'3 days later',
			'1 week later',
			'4 weeks later'
		]);
	});
});
