import { describe, expect, it } from 'vitest';
import { countByGroup, filterRows, groupOf, videoRows } from './videoRows';
import type { CostsSummary, InsightVideo, Pipeline, Video, VideoStatus } from './types';

// The contract for lib/videoRows.ts (the Videos table; the page filters in the browser).
//   type VideoGroup = 'needs-you' | 'being-made' | 'published' | 'stopped' | 'rejected' | 'archived'
//   groupOf(status: VideoStatus): VideoGroup
//   countByGroup(videos: Video[]): Record<VideoGroup | 'all', number>
//     Every key is present; a group with no videos counts 0.
//   interface VideoRow {
//     video: Video; group: VideoGroup;
//     recipe: string | null;   // the recipe's name
//     cost: number | null;     // usd from /costs/summary by_video
//     views: number | null;    // from /insights videos; null while its snapshots is [] (R4)
//     watched: number | null;  // avg_view_percent from /insights videos; same rule
//     note: string | null;     // 'stopped while <statusLabel(failed_status), lower case>' for a failed video
//   }
//   videoRows(videos: Video[], pipelines: Pipeline[], costs: CostsSummary['by_video'],
//             insights: InsightVideo[]): VideoRow[]   — same order as `videos`
//   filterRows(rows: VideoRow[], filter: { group: VideoGroup | 'all'; recipeId: number | null;
//             search: string }): VideoRow[]
//     All three must hold. Search: the title contains it, ignoring capitals and outer spaces;
//     an empty search keeps every row.

function video(id: number, over: Partial<Video> = {}): Video {
	return {
		id,
		created_at: '2026-11-29T09:00:00Z',
		pipeline_id: 1,
		status: 'published',
		is_test: false,
		practice: false,
		title: `Video ${id}`,
		plan: null,
		review: null,
		review_rounds: 0,
		error: null,
		failed_status: null,
		youtube_id: null,
		published_at: null,
		rating: 0,
		media_deleted_at: null,
		...over
	};
}

function recipe(id: number, name: string): Pipeline {
	return {
		id,
		name,
		created_at: '2026-11-01T09:00:00Z',
		active: true,
		last_run_at: null,
		niche: '',
		objective: '',
		audience: '',
		region_notes: '',
		genre: '',
		art_style: '',
		target_seconds: 30,
		every_days: 1,
		videos_per_run: 1,
		approval_mode: 'manual',
		auto_approve_score: 8,
		visibility: 'public',
		extra_notes: '',
		video_resolution: '720p',
		clip_seconds: 6,
		clip_buffer_pct: 10,
		keyframes: false,
		voice_style: 'legacy',
		narrator_name: '',
		narrator_voice_prompt: '',
		match_look: false,
		look_setting_words: '',
		look_cast_words: '',
		look_setting_key: null,
		look_cast_key: null
	};
}

function insight(id: number, views: number, avg_view_percent: number | null): InsightVideo {
	return {
		id,
		title: `Video ${id}`,
		published_at: '2026-11-20T09:00:00Z',
		views,
		likes: 0,
		comments: 0,
		avg_view_percent,
		cost_usd: 3
	};
}

const ALL_STATUSES: VideoStatus[] = [
	'queued',
	'generating',
	'reviewing',
	'awaiting_approval',
	'approved',
	'publishing',
	'published',
	'rejected',
	'failed',
	'archived'
];

describe('groupOf', () => {
	it('puts each of the ten statuses in one pill group', () => {
		expect(Object.fromEntries(ALL_STATUSES.map((status) => [status, groupOf(status)]))).toEqual({
			queued: 'being-made',
			generating: 'being-made',
			reviewing: 'being-made',
			awaiting_approval: 'needs-you',
			approved: 'being-made',
			publishing: 'being-made',
			published: 'published',
			rejected: 'rejected',
			failed: 'stopped',
			archived: 'archived'
		});
	});
});

describe('countByGroup', () => {
	it('counts each group and all videos, with zero for an empty group', () => {
		const videos = [
			video(1, { status: 'awaiting_approval' }),
			video(2, { status: 'awaiting_approval' }),
			video(3, { status: 'generating' }),
			video(4, { status: 'queued' }),
			video(5, { status: 'published' }),
			video(6, { status: 'failed', failed_status: 'generating' })
		];
		expect(countByGroup(videos)).toEqual({
			all: 6,
			'needs-you': 2,
			'being-made': 2,
			published: 1,
			stopped: 1,
			rejected: 0,
			archived: 0
		});
	});
});

describe('videoRows', () => {
	const recipes = [recipe(1, 'Animal Oddities'), recipe(2, 'Tiny History')];

	it('joins the recipe name, cost, views and watched, in the order given', () => {
		const rows = videoRows(
			[video(7, { pipeline_id: 2 }), video(3)],
			recipes,
			[
				{ video_id: 3, title: 'Video 3', usd: 3.05 },
				{ video_id: 7, title: 'Video 7', usd: 3.21 }
			],
			[insight(3, 2310, 76), insight(7, 842, 64)]
		);
		expect(rows.map((row) => row.video.id)).toEqual([7, 3]);
		expect(rows[0]).toMatchObject({
			group: 'published',
			recipe: 'Tiny History',
			cost: 3.21,
			views: 842,
			watched: 64,
			note: null
		});
		expect(rows[1]).toMatchObject({ recipe: 'Animal Oddities', cost: 3.05, views: 2310, watched: 76 });
	});

	it('leaves null where there is nothing to show yet, but keeps a real zero', () => {
		const [fresh, published] = videoRows(
			[video(1, { status: 'queued', pipeline_id: 99 }), video(2)],
			recipes,
			[],
			[insight(2, 0, null)]
		);
		expect(fresh).toMatchObject({ recipe: null, cost: null, views: null, watched: null });
		expect(published).toMatchObject({ views: 0, watched: null });
	});

	// Decision 17: /insights says views 0 before the first check; an empty `snapshots` tells
	// it from a real 0. A row without the field (old server, decision 12) keeps today's values.
	it('shows a dash for views and watched until the first viewer check', () => {
		const unchecked = { ...insight(2, 0, null), snapshots: [] };
		const checked = { ...insight(3, 0, null), snapshots: [{ checkpoint_hours: 1, views: 0, avg_view_percent: null }] };
		const old = insight(4, 120, 55);
		const [first, second, third] = videoRows([video(2), video(3), video(4)], recipes, [], [unchecked, checked, old]);
		expect(first).toMatchObject({ views: null, watched: null });
		expect(second).toMatchObject({ views: 0, watched: null });
		expect(third).toMatchObject({ views: 120, watched: 55 });
	});

	it('says where a stopped video stopped, in plain words', () => {
		const rows = videoRows(
			[
				video(1, { status: 'failed', failed_status: 'generating' }),
				video(2, { status: 'failed', failed_status: 'queued' }),
				video(3, { status: 'failed', failed_status: 'reviewing' })
			],
			recipes,
			[],
			[]
		);
		expect(rows.map((row) => row.note)).toEqual([
			'stopped while making clips',
			'stopped while planning',
			'stopped while checking quality'
		]);
	});
});

describe('filterRows', () => {
	const rows = videoRows(
		[
			video(1, { status: 'awaiting_approval', title: 'The octopus that walks on two legs' }),
			video(2, { status: 'awaiting_approval', pipeline_id: 2, title: 'The shortest war' }),
			video(3, { status: 'generating', title: 'Why flamingos stand on one leg' }),
			video(4, { status: 'published', title: 'The fish with a see-through head' }),
			video(5, { status: 'failed', failed_status: 'generating', pipeline_id: 2, title: 'The dancing plague' })
		],
		[recipe(1, 'Animal Oddities'), recipe(2, 'Tiny History')],
		[],
		[]
	);
	const ids = (kept: typeof rows) => kept.map((row) => row.video.id);
	const all = { group: 'all' as const, recipeId: null, search: '' };

	it('keeps every row with no filter set', () => {
		expect(ids(filterRows(rows, all))).toEqual([1, 2, 3, 4, 5]);
	});

	it('filters by group, by recipe and by words in the title', () => {
		expect(ids(filterRows(rows, { ...all, group: 'needs-you' }))).toEqual([1, 2]);
		expect(ids(filterRows(rows, { ...all, group: 'stopped' }))).toEqual([5]);
		expect(ids(filterRows(rows, { ...all, recipeId: 2 }))).toEqual([2, 5]);
		expect(ids(filterRows(rows, { ...all, search: ' OCTOPUS ' }))).toEqual([1]);
		expect(ids(filterRows(rows, { ...all, search: 'the' }))).toEqual([1, 2, 4, 5]);
	});

	it('needs every filter to hold at once', () => {
		expect(ids(filterRows(rows, { group: 'needs-you', recipeId: 2, search: 'the' }))).toEqual([2]);
		expect(ids(filterRows(rows, { group: 'published', recipeId: 2, search: '' }))).toEqual([]);
	});
});
