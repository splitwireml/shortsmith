import { describe, expect, it } from 'vitest';
import { videoSteps } from './videoSteps';
import type { Video, VideoStatus } from './types';

// The contract for lib/videoSteps.ts (used by StepTrack on Home and the video page).
//   videoSteps(video: Video): { label: string; state: 'done' | 'current' | 'stopped' | 'todo'; fill?: number }[] | null
//     Always five steps, labelled Plan, Clips, Check, Your OK, Publish (the mockup's words).
//     Steps before the current one are done, steps after it are todo.
//     A failed video is `stopped` at the step of its failed_status; a rejected one at Your OK.
//     null for an archived video (no track is shown). `fill` is free; these tests ignore it.

function video(status: VideoStatus, failed_status: VideoStatus | null = null): Video {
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
		failed_status,
		youtube_id: null,
		published_at: null,
		rating: 0,
		media_deleted_at: null
	};
}

function states(status: VideoStatus, failed_status: VideoStatus | null = null) {
	return videoSteps(video(status, failed_status))?.map((step) => step.state);
}

describe('videoSteps', () => {
	it('names the five steps in the mockup words', () => {
		expect(videoSteps(video('queued'))?.map((step) => step.label)).toEqual([
			'Plan',
			'Clips',
			'Check',
			'Your OK',
			'Publish'
		]);
	});

	it('marks the step a video is on now, earlier ones done and later ones to do', () => {
		expect(states('queued')).toEqual(['current', 'todo', 'todo', 'todo', 'todo']);
		expect(states('generating')).toEqual(['done', 'current', 'todo', 'todo', 'todo']);
		expect(states('reviewing')).toEqual(['done', 'done', 'current', 'todo', 'todo']);
		expect(states('awaiting_approval')).toEqual(['done', 'done', 'done', 'current', 'todo']);
		expect(states('approved')).toEqual(['done', 'done', 'done', 'done', 'current']);
		expect(states('publishing')).toEqual(['done', 'done', 'done', 'done', 'current']);
	});

	it('shows every step done once published', () => {
		expect(states('published')).toEqual(['done', 'done', 'done', 'done', 'done']);
	});

	it('stops a failed video at the step it was on when it failed', () => {
		expect(states('failed', 'queued')).toEqual(['stopped', 'todo', 'todo', 'todo', 'todo']);
		expect(states('failed', 'generating')).toEqual(['done', 'stopped', 'todo', 'todo', 'todo']);
		expect(states('failed', 'reviewing')).toEqual(['done', 'done', 'stopped', 'todo', 'todo']);
		expect(states('failed', 'approved')).toEqual(['done', 'done', 'done', 'done', 'stopped']);
		expect(states('failed', 'publishing')).toEqual(['done', 'done', 'done', 'done', 'stopped']);
	});

	it('stops a rejected video at Your OK', () => {
		expect(states('rejected')).toEqual(['done', 'done', 'done', 'stopped', 'todo']);
	});

	it('gives no track for an archived video', () => {
		expect(videoSteps(video('archived'))).toBeNull();
	});
});
