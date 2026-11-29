import { formatMoney, parseServerDate } from './format';
import { stageLabel } from './status';
import type { CostsSummary, Video } from './types';

export function spendingRows(summary: CostsSummary, videos: Video[]) {
	const names = new Map(summary.by_pipeline.map(({ pipeline_id, name }) => [pipeline_id, name]));
	const byId = new Map(videos.map((video) => [video.id, video]));
	const stages = Object.entries(summary.by_stage).map(([id, usd]) => ({ id, label: stageLabel(id), usd }));
	const recipes = summary.by_pipeline.map(({ pipeline_id, name, usd }) => ({
		id: String(pipeline_id), label: name ?? 'No particular recipe', usd,
		href: pipeline_id === null ? undefined : `/pipelines/${pipeline_id}`
	}));
	const videosWithCosts = summary.by_video.map((row) => {
		const video = byId.get(row.video_id);
		return { ...row, title: row.title || `Video ${row.video_id}`,
			recipe: video ? names.get(video.pipeline_id) : null, started: video?.created_at, isTest: video?.is_test };
	});
	const bySpend = (a: { usd: number }, b: { usd: number }) => b.usd - a.usd;
	return { stages: stages.sort(bySpend), recipes: recipes.sort(bySpend), videos: videosWithCosts.sort(bySpend) };
}

const dayLabel = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
const startedLabel = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', timeZone: 'UTC' });

export function spendingDate(value: string | undefined, now = new Date()): string {
	if (!value) return '—';
	const date = parseServerDate(value);
	if (!Number.isFinite(date.getTime())) return '—';
	const day = date.toISOString().slice(0, 10);
	if (day === now.toISOString().slice(0, 10)) return 'Today';
	const yesterday = new Date(now.getTime() - 86_400_000);
	return day === yesterday.toISOString().slice(0, 10) ? 'Yesterday' : startedLabel.format(date);
}

export function monthlyDays(spending: CostsSummary['by_day'], today = new Date()) {
	const byDay = new Map(spending.map(({ day, usd }) => [day, usd]));
	const dayOfMonth = today.getUTCDate();
	return Array.from({ length: dayOfMonth }, (_, index) => {
		const day = index + 1;
		const date = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), day));
		const iso = date.toISOString().slice(0, 10);
		const label = dayLabel.format(date);
		return { iso, label, usd: byDay.get(iso) ?? 0,
			tick: day === dayOfMonth ? 'Today' : day === 1 || day % 5 === 0 ? label : '' };
	});
}

export function summarizeSpending(days: ReturnType<typeof monthlyDays>): string {
	const paid = days.filter(({ usd }) => usd > 0);
	return paid.length ? `Daily spending this month: ${paid.map(({ label, usd }) => `${label}, ${formatMoney(usd)}`).join('; ')}.`
		: 'No spending has been recorded this month.';
}
