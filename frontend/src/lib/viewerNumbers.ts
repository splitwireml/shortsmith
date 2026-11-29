import { formatMoney } from './format';
import type { Snapshot, VideoDetail } from './types';

const checkpoints = [1, 6, 24, 48, 72, 168, 672];

export function byCheckpoint(snapshots: Snapshot[]): Snapshot[] {
	const newest = new Map<number, Snapshot>();
	for (const snapshot of snapshots) {
		const previous = newest.get(snapshot.checkpoint_hours);
		if (!previous || snapshot.id > previous.id) newest.set(snapshot.checkpoint_hours, snapshot);
	}
	return [...newest.values()].sort((a, b) => a.checkpoint_hours - b.checkpoint_hours);
}

export function latestSnapshot(snapshots: Snapshot[]): Snapshot | null {
	return byCheckpoint(snapshots).at(-1) ?? null;
}

export function nextCheckpoint(snapshots: Snapshot[]): number | null {
	const latest = latestSnapshot(snapshots)?.checkpoint_hours ?? 0;
	return checkpoints.find((hours) => hours > latest) ?? null;
}

export function checkpointWords(hours: number): string {
	if (hours === 1) return '1 hour later';
	if (hours < 24) return `${hours} hours later`;
	if (hours === 24) return '1 day later';
	if (hours === 168) return '1 week later';
	if (hours === 672) return '4 weeks later';
	return `${Math.round(hours / 24)} days later`;
}

const dollarsPerView = new Intl.NumberFormat('en-US', {
	style: 'currency', currency: 'USD', minimumFractionDigits: 3, maximumFractionDigits: 3
});

export function videoFacts(video: VideoDetail, total: number) {
	const score = video.review?.score;
	const views = latestSnapshot(video.snapshots)?.views ?? 0;
	const perView = views > 0 ? total / views : null;
	return [
		{ label: 'Quality check', value: typeof score === 'number' ? `${score} out of 10` : '—' },
		{ label: 'Cost', value: formatMoney(total) },
		...(perView === null ? [] : [{ label: 'Cost per view', value: perView > 0 && perView < 0.001
			? 'less than $0.001' : dollarsPerView.format(perView) }])
	];
}
