import { describe, expect, it } from 'vitest';
import { pickTab, videoTabs } from './videoTabs';
import type { Video, VideoStatus } from './types';

// The contract for lib/videoTabs.ts (the tabs on /videos/[id], held in ?tab=).
//   videoTabs(video: Video): { id: string; label: string }[]
//     First tab by status: awaiting_approval → decide, failed → stopped, published with a
//     real YouTube id → viewer-numbers, anything else → none extra. Then always
//     plan-and-scenes, cost, your-feedback. A practice upload (youtube_id 'practice-…')
//     is not really on YouTube, so it gets no viewer-numbers tab.
//   pickTab(tabs: { id: string }[], wanted: string | null | undefined): string
//     `wanted` when it is one of `tabs`, else the first tab's id.

function video(status: VideoStatus, youtube_id: string | null = null): Video {
	return {
		id: 1,
		created_at: '2026-11-29T09:00:00Z',
		pipeline_id: 1,
		status,
		is_test: false,
		practice: false,
		title: 'A video',
		plan: null,
		review: null,
		review_rounds: 0,
		error: status === 'failed' ? 'Something went wrong.' : null,
		failed_status: status === 'failed' ? 'generating' : null,
		youtube_id,
		published_at: youtube_id ? '2026-11-23T09:00:00Z' : null,
		rating: 0,
		media_deleted_at: null
	};
}

const ids = (v: Video) => videoTabs(v).map((tab) => tab.id);
const REST = ['plan-and-scenes', 'cost', 'your-feedback'];

describe('videoTabs', () => {
	it('opens a video waiting for you on Decide', () => {
		expect(ids(video('awaiting_approval'))).toEqual(['decide', ...REST]);
	});

	it('opens a stopped video on Why it stopped', () => {
		expect(ids(video('failed'))).toEqual(['stopped', ...REST]);
	});

	it('opens a video that is on YouTube on Viewer numbers', () => {
		expect(ids(video('published', 'dQw4w9WgXcQ'))).toEqual(['viewer-numbers', ...REST]);
	});

	it('gives a practice upload no Viewer numbers tab', () => {
		expect(ids(video('published', 'practice-1'))).toEqual(REST);
	});

	it('opens every other video on Plan and scenes', () => {
		const others: VideoStatus[] = [
			'queued',
			'generating',
			'reviewing',
			'approved',
			'publishing',
			'rejected',
			'archived'
		];
		for (const status of others) expect(ids(video(status))).toEqual(REST);
	});

	it('labels the tabs in the mockup words', () => {
		const label = (v: Video) => videoTabs(v).map((tab) => tab.label);
		expect(label(video('awaiting_approval'))).toEqual([
			'Decide',
			'Plan and scenes',
			'Cost',
			'Your feedback'
		]);
		expect(label(video('failed'))[0]).toBe('Why it stopped');
		expect(label(video('published', 'dQw4w9WgXcQ'))[0]).toBe('Viewer numbers');
	});
});

describe('pickTab', () => {
	const tabs = videoTabs(video('awaiting_approval'));

	it('keeps a tab the address asks for', () => {
		expect(pickTab(tabs, 'cost')).toBe('cost');
	});

	it('falls back to the first tab for an unknown, missing or out-of-place tab', () => {
		expect(pickTab(tabs, 'nonsense')).toBe('decide');
		expect(pickTab(tabs, null)).toBe('decide');
		expect(pickTab(tabs, undefined)).toBe('decide');
		// Viewer numbers exists on other videos, not on this one.
		expect(pickTab(tabs, 'viewer-numbers')).toBe('decide');
	});
});
