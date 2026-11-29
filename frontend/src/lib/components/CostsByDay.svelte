<script lang="ts">
	import { monthlyDays, summarizeSpending } from '$lib/costs';
	import { niceMax, ticks, xPositions, yAt } from '$lib/chart';
	import { formatMoney } from '$lib/format';
	import type { CostsSummary } from '$lib/types';

	let { spending }: { spending: CostsSummary['by_day'] } = $props();
	let width = $state(640);
	const top = 28, bottom = 208;
	const days = $derived(monthlyDays(spending));
	const tallest = $derived(days.reduce((best, day) => day.usd > best.usd ? day : best, days[0]));
	const max = $derived(niceMax(tallest.usd));
	const left = $derived(max < 0.1 ? 66 : 45);
	const right = $derived(Math.max(left + 80, width - 12));
	const slot = $derived((right - left) / days.length);
	const barWidth = $derived(Math.min(20, slot * 0.7));
	const positions = $derived(xPositions(days.length, left + slot / 2, right - slot / 2));
	const y = (value: number) => yAt(value, max, top, bottom);
	const ticksAsMoney = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD',
		minimumFractionDigits: 0, maximumSignificantDigits: 4 });
</script>

<section class="card">
	<h2>By day</h2>
	<p class="muted small">Dollars spent each day · this month so far</p>
	{#if tallest.usd <= 0}<p class="muted small">Nothing has been spent yet.</p>{/if}
	<div bind:clientWidth={width}>
		<svg viewBox="0 0 {Math.max(160, width)} 248" role="img" aria-label={summarizeSpending(days)}>
			{#each ticks(max) as tick (tick)}
				<line x1={left} x2={right} y1={y(tick)} y2={y(tick)} class:axis={tick === 0} />
				<text x={left - 6} y={y(tick)} text-anchor="end" dominant-baseline="middle">{ticksAsMoney.format(tick)}</text>
			{/each}
			{#each days as day, i (day.iso)}
				{@const x = positions[i]}
				{#if day.usd > 0}
					<rect x={x - barWidth / 2} y={y(day.usd)} width={barWidth} height={bottom - y(day.usd)} rx="2">
						<title>{day.label}: {formatMoney(day.usd)}</title>
					</rect>
					{#if day === tallest}
						<text class="peak" x={Math.min(right - 28, Math.max(left + 28, x))} y={y(day.usd) - 7} text-anchor="middle">{formatMoney(day.usd)}</text>
					{/if}
				{/if}
				{#if day.tick}
					{@const today = i === days.length - 1}
					{@const closeToToday = !today && positions.at(-1)! - x < 46}
					<text x={today ? right : x} y={bottom + (closeToToday ? 33 : 17)} text-anchor={today ? 'end' : 'middle'}>{day.tick}</text>
				{/if}
			{/each}
		</svg>
	</div>
	<div class="sr-only"><table>
		<caption>Daily spending this month</caption>
		<thead><tr><th scope="col">Day</th><th scope="col">Cost</th></tr></thead>
		<tbody>{#each days as day (day.iso)}<tr><th scope="row">{day.label}</th><td>{formatMoney(day.usd)}</td></tr>{/each}</tbody>
	</table></div>
</section>

<style>
	section { flex: 999 1 480px; padding: 20px; }
	h2 { margin-bottom: 4px; }
	p { margin-bottom: 8px; }
	svg { display: block; width: 100%; height: auto; }
	line { stroke: var(--chart-grid); }
	.axis { stroke: var(--chart-axis); }
	text { font-size: var(--text-compact); fill: var(--ink-muted); }
	rect, .peak { fill: var(--ink); }
	.peak { font-weight: 700; }
</style>
