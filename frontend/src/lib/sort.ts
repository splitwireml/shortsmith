// Client-side ordering for the videos list (docs/04 §3).

import { parseServerDate } from './format';
import type { Video } from './types';

export type SortOrder = 'newest' | 'oldest' | 'name-az' | 'name-za';

function displayName(video: Video): string {
	return video.title || 'A new video';
}

export function sortVideos(videos: Video[], order: SortOrder): Video[] {
	const sorted = [...videos];
	if (order === 'newest' || order === 'oldest') {
		const direction = order === 'newest' ? -1 : 1;
		sorted.sort((a, b) => {
			const byTime = parseServerDate(a.created_at).getTime() - parseServerDate(b.created_at).getTime();
			if (byTime !== 0) return byTime * direction;
			return (a.id - b.id) * direction;
		});
		return sorted;
	}
	const direction = order === 'name-az' ? 1 : -1;
	sorted.sort((a, b) => {
		const byName = displayName(a).localeCompare(displayName(b), undefined, {
			sensitivity: 'accent'
		});
		if (byName !== 0) return byName * direction;
		return (a.id - b.id) * direction;
	});
	return sorted;
}
