import { stageLabel, statusLabel } from './status';
import type { CostEvent, CostsSummary, InsightVideo, Pipeline, Video, VideoStatus } from './types';

export type VideoGroup = 'needs-you' | 'being-made' | 'published' | 'stopped' | 'rejected' | 'archived';

const groups: Record<VideoStatus, VideoGroup> = {
	queued: 'being-made', generating: 'being-made', reviewing: 'being-made',
	awaiting_approval: 'needs-you', approved: 'being-made', publishing: 'being-made',
	published: 'published', rejected: 'rejected', failed: 'stopped', archived: 'archived'
};

export function groupOf(status: VideoStatus): VideoGroup {
	return groups[status];
}

export function countByGroup(videos: Video[]): Record<VideoGroup | 'all', number> {
	const counts = { all: videos.length, 'needs-you': 0, 'being-made': 0, published: 0, stopped: 0, rejected: 0, archived: 0 };
	for (const video of videos) counts[groupOf(video.status)]++;
	return counts;
}

export interface VideoRow {
	video: Video;
	group: VideoGroup;
	recipe: string | null;
	cost: number | null;
	views: number | null;
	watched: number | null;
	note: string | null;
}

export function videoRows(videos: Video[], pipelines: Pipeline[], costs: CostsSummary['by_video'], insights: InsightVideo[]): VideoRow[] {
	const recipes = new Map(pipelines.map(({ id, name }) => [id, name]));
	const spending = new Map(costs.map(({ video_id, usd }) => [video_id, usd]));
	const numbers = new Map(insights.filter((insight) => insight.snapshots?.length !== 0)
		.map((insight) => [insight.id, insight]));
	return videos.map((video) => ({
		video,
		group: groupOf(video.status),
		recipe: recipes.get(video.pipeline_id) ?? null,
		cost: spending.get(video.id) ?? null,
		views: numbers.get(video.id)?.views ?? null,
		watched: numbers.get(video.id)?.avg_view_percent ?? null,
		note: video.status === 'failed' && video.failed_status
			? `stopped while ${statusLabel(video.failed_status === 'approved' ? 'publishing' : video.failed_status).toLowerCase()}`
			: null
	}));
}

export function filterRows(rows: VideoRow[], { group, recipeId, search }: {
	group: VideoGroup | 'all'; recipeId: number | null; search: string;
}): VideoRow[] {
	const query = search.trim().toLowerCase();
	return rows.filter(({ video, group: rowGroup }) => (group === 'all' || rowGroup === group)
		&& (recipeId === null || video.pipeline_id === recipeId)
		&& video.title.toLowerCase().includes(query));
}

export function videoThumbnail(video: Video): string | null {
	return video.media_deleted_at || video.status === 'queued' ? null
		: `/api/media/videos/${video.id}/thumb.png?stage=${video.status}`;
}

export function videoCostTotals(events: CostEvent[]) {
	let total = 0;
	const stages = new Map<string, number>();
	for (const { stage, cost_usd } of events) {
		total += cost_usd;
		stages.set(stage, (stages.get(stage) ?? 0) + cost_usd);
	}
	const items = [...stages].map(([id, usd]) => ({ id, label: stageLabel(id), usd })).sort((a, b) => b.usd - a.usd);
	return { total, items };
}
