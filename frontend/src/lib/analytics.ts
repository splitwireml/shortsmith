import { parseServerDate } from './format';
import type { InsightVideo, Pipeline } from './types';
import { checkpointWords } from './viewerNumbers';

function sum(values: number[]): number {
	return values.reduce((total, value) => total + value, 0);
}

export function totals(rows: InsightVideo[]) {
	const counts = rows.filter((row) => row.views !== 0 || row.snapshots?.length !== 0);
	const watched = rows.flatMap((row) => row.avg_view_percent ?? []);
	const subscribers = rows.flatMap((row) => row.subscribers_gained ?? []);
	const views = counts.length ? sum(counts.map((row) => row.views)) : null;
	return {
		views,
		watched: watched.length ? sum(watched) / watched.length : null,
		subscribers: subscribers.length ? sum(subscribers) : null,
		costPerView: views ? sum(rows.map((row) => row.cost_usd)) / views : null
	};
}

export function byRecipe(rows: InsightVideo[], pipelines: Pipeline[]) {
	return pipelines.flatMap(({ id, name }) => {
		const matches = rows.filter((row) => row.pipeline_id === id);
		if (!matches.length) return [];
		const { views, watched } = totals(matches);
		return [{ pipeline_id: id, name, published: matches.length, views, watched }];
	}).sort((a, b) => (b.views ?? -1) - (a.views ?? -1));
}

const checkpointLabel = (hours: number) => checkpointWords(hours).replace(/ later$/, '');
const publishedTime = (date: string | null) => (date && parseServerDate(date).getTime()) || 0;

export function recentSeries(rows: InsightVideo[]) {
	const recent = rows.filter((row) => row.snapshots?.length).sort((a, b) =>
		publishedTime(b.published_at) - publishedTime(a.published_at) || b.id - a.id).slice(0, 3);
	const checkpoints = new Set<number>();
	const title = (row: InsightVideo) => row.title || `Video ${row.id}`;
	const series = recent.map((row, index) => ({
		label: recent.some((other) => other.id !== row.id && title(other) === title(row))
			? `${title(row)} (video ${row.id})` : title(row),
		color: `var(--series-${index + 1})`,
		points: [...(row.snapshots ?? [])].sort((a, b) => a.checkpoint_hours - b.checkpoint_hours)
			.map(({ checkpoint_hours, views }) => {
				checkpoints.add(checkpoint_hours);
				return { x: checkpointLabel(checkpoint_hours), y: views };
			})
	}));
	const xLabels = [...checkpoints].sort((a, b) => a - b).map(checkpointLabel);
	return { series, xLabels };
}

const dollarsPerView = new Intl.NumberFormat('en-US', {
	style: 'currency', currency: 'USD', minimumFractionDigits: 3, maximumFractionDigits: 3
});

export function formatCostPerView(usd: number | null | undefined): string {
	return usd == null ? 'Not known yet' : usd > 0 && usd < 0.001
		? 'less than $0.001' : dollarsPerView.format(usd);
}

export function insightsPath(recipeId: string): string {
	return recipeId ? `/insights?pipeline_id=${encodeURIComponent(recipeId)}` : '/insights';
}
