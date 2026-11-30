import { describe, expect, it } from 'vitest';
import { byRecipe, recentSeries, totals } from './analytics';
import type { InsightVideo, Pipeline } from './types';

// The contract for lib/analytics.ts (the /analytics page, from GET /insights rows).
// InsightVideo gains four optional fields: pipeline_id, shares, subscribers_gained and
// snapshots: {checkpoint_hours, views, avg_view_percent}[]. An old server (before the
// owner's restart, decision 12) leaves all four out, and nothing may throw on that.
//   totals(rows: InsightVideo[]): { views: number | null; watched: number | null;
//                                   subscribers: number | null; costPerView: number | null }
//     views: sum of views. watched: mean of the known avg_view_percent. subscribers: sum
//     of the known subscribers_gained. costPerView: sum of cost_usd ÷ sum of views.
//     Unknowns are skipped; null (never 0 or NaN) when nothing is known, and costPerView
//     is null while views are 0.
//   byRecipe(rows: InsightVideo[], pipelines: Pipeline[]): { pipeline_id: number; name: string;
//                                   published: number; views: number; watched: number | null }[]
//     One entry per recipe with published videos, most views first; watched as in totals.
//     A row whose recipe is not in `pipelines` (deleted, or an old row) is left out.
//   recentSeries(rows: InsightVideo[]): { series: { label: string; color: string;
//                                   points: { x: string; y: number }[] }[]; xLabels: string[] }
//     LineChart props for the three most recently published videos that have numbers,
//     newest first: label is the title, colours var(--series-1..3) in that order, one point
//     per snapshot (x '1 hour', '6 hours', '1 day', … as on the video page, y views).
//     xLabels: every checkpoint any of the lines reached, lowest first.

function row(id: number, over: Partial<InsightVideo> = {}): InsightVideo {
	return {
		id,
		title: `Video ${id}`,
		published_at: '2026-11-20T09:00:00Z',
		views: 0,
		likes: 0,
		comments: 0,
		avg_view_percent: null,
		cost_usd: 0,
		pipeline_id: 1,
		shares: null,
		subscribers_gained: null,
		snapshots: [],
		...over
	};
}

// What the server sent before R4.
function oldRow(id: number, views: number, avg_view_percent: number | null, cost_usd: number): InsightVideo {
	return { id, title: `Video ${id}`, published_at: '2026-11-20T09:00:00Z', views, likes: 0, comments: 0, avg_view_percent, cost_usd };
}

function snaps(...pairs: [number, number][]) {
	return pairs.map(([checkpoint_hours, views]) => ({ checkpoint_hours, views, avg_view_percent: null }));
}

function recipe(id: number, name: string): Pipeline {
	return {
		id, name, created_at: '2026-11-01T09:00:00Z', active: true, last_run_at: null,
		niche: '', objective: '', audience: '', region_notes: '', genre: '', art_style: '',
		target_seconds: 30, every_days: 1, videos_per_run: 1, approval_mode: 'manual',
		auto_approve_score: 8, visibility: 'public', extra_notes: '', video_resolution: '720p',
		clip_seconds: 6, clip_buffer_pct: 10, keyframes: false, voice_style: 'legacy',
		narrator_name: '', narrator_voice_prompt: '',
		match_look: false, look_setting_words: '', look_cast_words: '',
		look_setting_key: null, look_cast_key: null
	};
}

describe('totals', () => {
	it('adds views and subscribers, averages watched and divides cost by views, skipping unknowns', () => {
		const found = totals([
			row(1, { views: 2310, avg_view_percent: 76, subscribers_gained: 14, cost_usd: 3.05 }),
			row(2, { views: 1204, avg_view_percent: null, subscribers_gained: null, cost_usd: 3.08 }),
			row(3, { views: 842, avg_view_percent: 64, subscribers_gained: 4, cost_usd: 3.21 })
		]);
		expect(found).toMatchObject({ views: 4356, watched: 70, subscribers: 18 });
		expect(found.costPerView).toBeCloseTo(9.34 / 4356, 8);
	});

	it('says null, not 0 or NaN, for what is not known', () => {
		expect(totals([])).toMatchObject({ views: null, watched: null, subscribers: null, costPerView: null });
		const unseen = row(1, { views: 0, cost_usd: 2.5, snapshots: snaps([1, 0]) });
		expect(totals([unseen])).toMatchObject({ views: 0, watched: null, subscribers: null, costPerView: null });
	});
});

describe('byRecipe', () => {
	it('groups published videos under their recipe name, most views first', () => {
		const rows = [
			row(1, { pipeline_id: 2, views: 842, avg_view_percent: 64 }),
			row(2, { pipeline_id: 1, views: 2310, avg_view_percent: 76 }),
			row(3, { pipeline_id: 1, views: 1204, avg_view_percent: null }),
			row(4, { pipeline_id: 99, views: 5000 }) // its recipe was deleted
		];
		const recipes = [recipe(1, 'Animal Oddities'), recipe(2, 'Tiny History'), recipe(3, 'Nothing yet')];
		expect(byRecipe(rows, recipes)).toEqual([
			{ pipeline_id: 1, name: 'Animal Oddities', published: 2, views: 3514, watched: 76 },
			{ pipeline_id: 2, name: 'Tiny History', published: 1, views: 842, watched: 64 }
		]);
	});
});

describe('recentSeries', () => {
	it('draws the three newest videos that have numbers, newest first, one point per check', () => {
		const rows = [
			row(1, { title: 'Oldest', published_at: '2026-11-10T09:00:00Z',
				snapshots: snaps([1, 50], [6, 90], [24, 120], [48, 150], [72, 170], [168, 200]) }),
			row(2, { title: 'Fish', published_at: '2026-11-27T09:00:00Z',
				snapshots: snaps([1, 200], [6, 600], [24, 1000], [48, 1204]) }),
			row(3, { title: 'Just out', published_at: '2026-11-29T08:40:00Z', snapshots: [] }),
			row(4, { title: 'Sea otters', published_at: '2026-11-23T09:00:00Z',
				snapshots: snaps([1, 300], [6, 900], [24, 1500], [48, 2000], [72, 2310]) }),
			row(5, { title: 'Emperor', published_at: '2026-11-25T09:00:00Z',
				snapshots: snaps([1, 100], [6, 300], [24, 500], [48, 700], [72, 842]) })
		];
		const { series, xLabels } = recentSeries(rows);
		expect(series.map(({ label, color }) => [label, color])).toEqual([
			['Fish', 'var(--series-1)'],
			['Emperor', 'var(--series-2)'],
			['Sea otters', 'var(--series-3)']
		]);
		expect(series[0].points).toEqual([
			{ x: '1 hour', y: 200 },
			{ x: '6 hours', y: 600 },
			{ x: '1 day', y: 1000 },
			{ x: '2 days', y: 1204 }
		]);
		expect(xLabels).toEqual(['1 hour', '6 hours', '1 day', '2 days', '3 days']);
	});
});

describe('rows from an old server (decision 12)', () => {
	it('still gives totals, and no recipe groups or chart lines, without throwing', () => {
		const rows = [oldRow(1, 100, 50, 1), oldRow(2, 300, null, 1)];
		expect(totals(rows)).toMatchObject({ views: 400, watched: 50, subscribers: null });
		expect(totals(rows).costPerView).toBeCloseTo(0.005, 8);
		expect(byRecipe(rows, [recipe(1, 'Animal Oddities')])).toEqual([]);
		expect(recentSeries(rows)).toEqual({ series: [], xLabels: [] });
	});
});
