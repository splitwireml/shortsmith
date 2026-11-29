<script lang="ts">
	import { formatCostPerView } from '$lib/analytics';
	import { formatMoney } from '$lib/format';
	import type { CostsSummary } from '$lib/types';
	import Button from './ui/Button.svelte';
	import KeyValueList from './ui/KeyValueList.svelte';
	import Meter from './ui/Meter.svelte';
	import Money from './ui/Money.svelte';

	let { summary, detail = false, cap = null }: {
		summary: CostsSummary | null;
		detail?: boolean;
		cap?: number | null;
	} = $props();

	const month = $derived(summary?.month);
	const items = $derived(month ? [
		{ label: 'Left this month', value: formatMoney(Math.max(0, month.budget_usd - month.spent_usd)) },
		detail ? { label: 'At this pace, month ends at', value: `about ${formatMoney(month.projected_usd)}` }
			: { label: 'Month will end at about', value: formatMoney(month.projected_usd) },
		...(detail ? [
			{ label: 'Most one video may cost', value: cap === null ? 'Not yet known' : formatMoney(cap) },
			{ label: 'Cost per view', value: formatCostPerView(summary?.cost_per_view) }
		] : [])
	] : []);
</script>

<section class={['card', { detail }]}>
	<h2>{detail ? 'This month' : 'Money spent this month'}</h2>
	{#if month}
		<p class="figure">
			<strong><Money usd={month.spent_usd} /></strong>
			<span class="muted">of <Money usd={month.budget_usd} /></span>
		</p>
		<Meter value={month.spent_usd} max={month.budget_usd} label="Monthly budget used" size={detail ? 'lg' : 'md'} />
		<KeyValueList {items} />
		{#if !detail}<Button href="/costs" variant="link" size="sm">See where the money went</Button>{/if}
	{:else}
		<p class="muted">Spending could not be loaded just now. <a href="/costs">Open Money spent</a></p>
	{/if}
</section>

<style>
	section { display: grid; gap: 12px; justify-items: stretch; }
	h2 { color: var(--ink-muted); font: 600 var(--text-xs) var(--font-text); }
	h2, p { margin: 0; }
	.figure { display: flex; flex-wrap: wrap; gap: 4px 8px; align-items: baseline; font-size: var(--text-xs); }
	.figure strong { font: 600 var(--text-stat)/1 var(--font-display); letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
	.detail { align-content: start; gap: 16px; padding: 20px; }
	.detail .figure strong { font-size: var(--text-hero); }
	section :global(.linklike) { justify-self: start; }
</style>
