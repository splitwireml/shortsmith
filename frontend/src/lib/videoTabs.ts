import type { Video } from './types';

export function isOnYoutube(video: Video): boolean {
	return video.status === 'published' && !!video.youtube_id && !video.youtube_id.startsWith('practice-');
}

export function videoTabs(video: Video): { id: string; label: string }[] {
	const first = video.status === 'awaiting_approval' ? { id: 'decide', label: 'Decide' }
		: video.status === 'failed' ? { id: 'stopped', label: 'Why it stopped' }
		: isOnYoutube(video) ? { id: 'viewer-numbers', label: 'Viewer numbers' }
		: null;
	return [
		...(first ? [first] : []),
		{ id: 'plan-and-scenes', label: 'Plan and scenes' },
		{ id: 'cost', label: 'Cost' },
		{ id: 'your-feedback', label: 'Your feedback' }
	];
}

export function pickTab(tabs: { id: string }[], wanted: string | null | undefined): string {
	return tabs.find(({ id }) => id === wanted)?.id ?? tabs[0]?.id ?? '';
}

const highlightTabs: Record<string, string> = {
	'approve-video': 'decide',
	'reject-video': 'decide',
	'input-reject-reason': 'decide',
	'retry-video': 'stopped',
	'publish-as-is-video': 'stopped',
	'video-cost': 'cost',
	'video-feedback': 'your-feedback',
	'input-feedback-note': 'your-feedback'
};

export function tabForHighlight(id: string): string | undefined {
	return highlightTabs[id];
}
