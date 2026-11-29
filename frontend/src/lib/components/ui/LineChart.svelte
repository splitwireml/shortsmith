<script lang="ts">
	import { niceMax, ticks, xPositions, yAt } from '$lib/chart';

	type Point = { x: string; y: number };
	let {
		series, xLabels, summary
	}: {
		series: { label: string; color: string; points: Point[] }[];
		xLabels: string[];
		summary: string;
	} = $props();

	const left = 44, right = 420, top = 20, bottom = 210;
	const positions = $derived.by(() => {
		const x = xPositions(xLabels.length, left, right);
		return new Map(xLabels.map((label, index) => [label, x[index]]));
	});
	const lines = $derived(series.map((line) => ({
		...line,
		points: line.points.filter((point) => positions.has(point.x) && Number.isFinite(point.y))
	})));
	const max = $derived(niceMax(Math.max(0, ...lines.flatMap((line) => line.points.map((point) => point.y)))));
	const number = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 5 });
	const y = (value: number) => yAt(value, max, top, bottom);
</script>

{#if series.length > 1}
	<ul class="legend" aria-hidden="true">
		{#each series as line (line.label)}
			<li><span class="sample" style:--series={line.color}></span>{line.label}</li>
		{/each}
	</ul>
{/if}
<svg viewBox="0 0 490 240" role="img" aria-label={summary}>
	{#each ticks(max) as tick (tick)}
		<line x1={left} x2={right} y1={y(tick)} y2={y(tick)} class={tick === 0 ? 'axis' : 'grid'} />
		<text x={left - 8} y={y(tick)} text-anchor="end" dominant-baseline="middle">{number.format(tick)}</text>
	{/each}
	{#each positions as [label, x] (label)}
		<text {x} y={bottom + 20} text-anchor="middle">{label}</text>
	{/each}
	{#each lines as line (line.label)}
		{@const last = line.points.at(-1)}
		{#if last}
			<polyline points={line.points.map((point) => `${positions.get(point.x)},${y(point.y)}`).join(' ')}
				fill="none" stroke={line.color} stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" />
			{#each line.points as point (point.x)}
				<circle cx={positions.get(point.x)} cy={y(point.y)} r="3" fill={line.color} />
			{/each}
			<text x={(positions.get(last.x) ?? left) + 7} y={y(last.y)} dominant-baseline="middle" class="value">{number.format(last.y)}</text>
		{/if}
	{/each}
</svg>

<style>
	svg { display: block; width: 100%; height: auto; }
	text { font-family: var(--font-text); font-size: var(--text-compact); fill: var(--ink-muted); }
	.value { fill: var(--ink); font-weight: 600; }
	.grid { stroke: var(--chart-grid); }
	.axis { stroke: var(--chart-axis); }
	.legend { display: flex; flex-wrap: wrap; gap: 8px 16px; margin: 0; padding: 0; list-style: none; color: var(--ink-muted); font-size: var(--text-xs); }
	.legend li { display: inline-flex; align-items: center; gap: 6px; }
	.sample { width: 12px; height: 3px; border-radius: var(--radius-pill); background: var(--series); }
</style>
