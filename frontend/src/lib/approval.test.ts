import { describe, expect, it } from 'vitest';
import { approveLabel, approvedMessage } from './approval';
import type { Video } from './types';

// The contract for lib/approval.ts (shared by Home's NeedsYouCard and the video page's
// VideoDecision; the words are today's, moved from routes/videos/[id]/+page.svelte).
// Approving never uploads when the video is a practice one or practice mode is on now.
//   approveLabel(video: Video, practiceNow: boolean): string
//   approvedMessage(video: Video, practiceNow: boolean): string   — the notice after approving

function video(practice: boolean): Video {
	return {
		id: 1,
		created_at: '2026-11-29T09:00:00Z',
		pipeline_id: 1,
		status: 'awaiting_approval',
		is_test: false,
		practice,
		title: 'A video',
		plan: null,
		review: null,
		review_rounds: 0,
		error: null,
		failed_status: null,
		youtube_id: null,
		published_at: null,
		rating: 0,
		media_deleted_at: null
	};
}

describe('approveLabel', () => {
	it('calls a practice video a practice video, whatever practice mode is now', () => {
		expect(approveLabel(video(true), false)).toBe('Approve practice video');
		expect(approveLabel(video(true), true)).toBe('Approve practice video');
	});

	it('warns that nothing is uploaded for a real video while practice mode is on', () => {
		expect(approveLabel(video(false), true)).toBe('Approve (nothing uploaded)');
	});

	it('says it publishes a real video with practice mode off', () => {
		expect(approveLabel(video(false), false)).toBe('Approve and publish');
	});
});

describe('approvedMessage', () => {
	const practiceDone = 'Approved. This will finish without uploading to YouTube.';

	it('says nothing is uploaded when the video or the mode is practice', () => {
		expect(approvedMessage(video(true), false)).toBe(practiceDone);
		expect(approvedMessage(video(true), true)).toBe(practiceDone);
		expect(approvedMessage(video(false), true)).toBe(practiceDone);
	});

	it('says a real video will be published', () => {
		expect(approvedMessage(video(false), false)).toBe('Approved. It will be published in a moment.');
	});
});
