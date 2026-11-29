import type { Clip, Video, VideoDetail, VideoStatus } from './types';

const labels = ['Plan', 'Clips', 'Check', 'Your OK', 'Publish'];
const indexOfStep: Record<VideoStatus, number> = {
	queued: 0, generating: 1, reviewing: 2, awaiting_approval: 3, approved: 4,
	publishing: 4, published: 5, rejected: 3, failed: 0, archived: 0
};

export function clipProgress(clips: Clip[]) {
	return { done: clips.filter((clip) => clip.file !== null).length, total: clips.length };
}

type Step = { label: string; state: 'done' | 'current' | 'stopped' | 'todo'; fill?: number };

export function videoSteps(video: Video & { clips?: Clip[] }): Step[] | null {
	if (video.status === 'archived') return null;
	const status = video.status === 'failed' ? video.failed_status ?? 'queued' : video.status;
	const index = indexOfStep[status];
	const stopped = video.status === 'failed' || video.status === 'rejected';
	const progress = video.status === 'generating' && video.clips ? clipProgress(video.clips) : null;
	return labels.map((label, i) => ({
		label,
		state: i < index ? 'done' : i > index ? 'todo' : stopped ? 'stopped' : 'current',
		...(i === index && progress?.total ? { fill: progress.done / progress.total } : {})
	}));
}

export function showVideoPlayer(video: Video): boolean {
	if (video.media_deleted_at) return false;
	return video.status === 'failed'
		? ['reviewing', 'approved', 'publishing'].some((status) => status === video.failed_status)
		: ['reviewing', 'awaiting_approval', 'approved', 'publishing', 'published', 'rejected'].includes(video.status);
}

export function canPublishAsIs(video: VideoDetail): boolean {
	return video.status === 'failed' && !video.media_deleted_at
		&& (video.failed_status === 'generating' || video.failed_status === 'reviewing')
		&& clipProgress(video.clips).done > 0;
}

export function clipWasFlagged(video: VideoDetail, clip: Clip): boolean {
	const originalPrompt = video.plan?.scenes?.[clip.index]?.prompt;
	return video.review_rounds > 0 && originalPrompt !== undefined && clip.prompt !== originalPrompt;
}

export function remadeScenes(video: VideoDetail): number[] {
	return video.clips.filter((clip) => clip.storage_key !== null && clipWasFlagged(video, clip)).map((clip) => clip.index);
}

export function videoDuration(video: Video): string | undefined {
	const seconds = video.plan?.scenes?.reduce((sum, scene) => sum + (scene.seconds ?? 0), 0);
	if (!seconds) return undefined;
	return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}
