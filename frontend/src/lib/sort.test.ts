import { describe, expect, it } from 'vitest';
import { sortVideos } from './sort';
import type { Video } from './types';

// Only the fields the sort reads matter; the rest is filler so the type holds.
function video(id: number, title: string, created_at: string): Video {
	return {
		id,
		created_at,
		pipeline_id: 1,
		status: 'published',
		is_test: false,
		practice: false,
		title,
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

const ids = (videos: Video[]) => videos.map((v) => v.id);

describe('sortVideos', () => {
	// Listed out of order on purpose. #5 shares #2's time: ties go by id.
	const videos = [
		video(1, 'apple', '2026-11-20T09:00:00Z'),
		video(2, 'Banana', '2026-11-22T09:00:00Z'),
		video(3, '', '2026-11-19T09:00:00Z'),
		video(4, "A dog's day", '2026-11-21T09:00:00Z'),
		video(5, 'cherry', '2026-11-22T09:00:00Z')
	];

	it('sorts by when the video was made, both ways', () => {
		expect(ids(sortVideos(videos, 'newest'))).toEqual([5, 2, 4, 1, 3]);
		expect(ids(sortVideos(videos, 'oldest'))).toEqual([3, 1, 4, 2, 5]);
	});

	it('sorts by name both ways, ignoring capitals; untitled reads as "A new video"', () => {
		// "a dog's day" < "a new video" (untitled #3) < "apple" < "Banana" < "cherry"
		expect(ids(sortVideos(videos, 'name-az'))).toEqual([4, 3, 1, 2, 5]);
		expect(ids(sortVideos(videos, 'name-za'))).toEqual([5, 2, 1, 3, 4]);
	});

	it('returns a new list and leaves the loaded one alone', () => {
		const sorted = sortVideos(videos, 'name-az');
		expect(sorted).not.toBe(videos);
		expect(ids(videos)).toEqual([1, 2, 3, 4, 5]);
	});
});
