<script lang="ts">
	import { byCheckpoint, checkpointWords, nextCheckpoint } from '$lib/viewerNumbers';
	import type { Snapshot } from '$lib/types';
	import LineChart from './ui/LineChart.svelte';
	import StatTile from './ui/StatTile.svelte';

	let { snapshots }: { snapshots: Snapshot[] } = $props();

	const rows = $derived(byCheckpoint(snapshots));
	const latest = $derived(rows.at(-1));
	const next = $derived(nextCheckpoint(snapshots));
	const unknown = 'Not yet known';
	const number = (value: number | null) => value?.toLocaleString() ?? unknown;
	const percent = (value: number | null) => value === null ? unknown : `${Math.round(value)}%`;
	const tick = (hours: number) => checkpointWords(hours).replace(' later', '');
	const points = $derived(rows.map((row) => ({ x: tick(row.checkpoint_hours), y: row.views })));
	const xLabels = $derived([...points.map(({ x }) => x), ...(next === null ? [] : [tick(next)])]);
	const tiles = $derived(latest ? [
		{ label: 'Views', value: number(latest.views) },
		{ label: 'Watched', value: percent(latest.avg_view_percent) },
		{ label: 'Likes', value: number(latest.likes) },
		{ label: 'Comments', value: number(latest.comments) },
		{ label: 'Shares', value: number(latest.shares) },
		{ label: 'New subscribers', value: number(latest.subscribers_gained) }
	] : []);
</script>

{#if latest}
	<div class="tiles">
		{#each tiles as item (item.label)}
			<StatTile label={item.label} value={item.value}
				--tile-value-size={item.value === unknown ? 'var(--text-base)' : 'var(--text-panel)'} />
		{/each}
	</div>
	<div class="numbers">
		<section class="card chart">
			<h2>Views since publishing</h2>
			<p class="muted small">Counted at each check.{next === null ? '' : ` The next check is ${tick(next)} after publishing.`}</p>
			<!-- svelte-ignore a11y_no_noninteractive_tabindex (Scrollable chart needs keyboard access.) -->
			<div class="chart-scroll" tabindex="0" role="region" aria-label="Views chart">
				<div class="chart-body">
					<LineChart series={[{ label: 'Views', color: 'var(--ink)', points }]} {xLabels}
						summary={`Views after publishing: ${points.map((point) => `${point.y.toLocaleString()} at ${point.x}`).join(', ')}.`} />
				</div>
			</div>
		</section>
		<section class="card checkpoints">
			<h2>Check by check</h2>
			<!-- svelte-ignore a11y_no_noninteractive_tabindex (Scrollable table needs keyboard access.) -->
			<div class="table-scroll" tabindex="0" role="region" aria-label="Viewer numbers by checkpoint">
				<table class="data">
					<thead><tr><th scope="col">When</th><th scope="col">Views</th><th scope="col">Watched</th></tr></thead>
					<tbody>
						{#each rows as row (row.id)}
							<tr>
								<td>{checkpointWords(row.checkpoint_hours)}</td>
								<td>{number(row.views)}</td>
								<td>{row.avg_view_percent === null ? '—' : percent(row.avg_view_percent)}</td>
							</tr>
						{/each}
						{#if next !== null}
							<tr class="muted"><td>{checkpointWords(next)}</td><td colspan="2">To be collected</td></tr>
						{/if}
					</tbody>
				</table>
			</div>
			<p class="muted small">“Watched” takes two to three days to appear, because YouTube works it out slowly.</p>
		</section>
	</div>
{:else}
	<section class="card">
		<h2>Viewer numbers</h2>
		<p class="muted">Numbers appear here an hour after publishing.</p>
	</section>
{/if}

<style>
	.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(112px, 100%), 1fr)); gap: 10px; }
	.numbers { display: flex; gap: var(--gap-cards); flex-wrap: wrap; }
	.chart { flex: 999 1 350px; }
	.chart-scroll { overflow-x: auto; }
	.chart-body { min-width: 490px; }
	.checkpoints { flex: 1 1 260px; }
	h2 { font-size: var(--text-h3); }
	p { margin: 0; }
	.table-scroll { border: 0; border-radius: 0; }
	table { font-variant-numeric: tabular-nums; }
	table.data :is(td, th) { padding: 6px 4px; font-size: var(--text-xs); }
	table.data :is(td, th):not(:first-child) { text-align: right; }
	.checkpoints p { margin-top: 6px; }
</style>
