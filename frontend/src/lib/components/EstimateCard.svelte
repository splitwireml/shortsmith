<script lang="ts">
	import { fetchEstimate, type CostEstimate } from '$lib/estimate';
	import { canPriceRecipe } from '$lib/recipeSteps';
	import { formatMoney } from '$lib/format';
	import type { PipelineInput } from '$lib/types';
	import Button from './ui/Button.svelte';
	import KeyValueList from './ui/KeyValueList.svelte';
	import Money from './ui/Money.svelte';
	import Notice from './ui/Notice.svelte';

	let { value, budget, busy, disabled, mode, onSave }: {
		value: PipelineInput; budget: number | null; busy: boolean; disabled: boolean; mode: 'new' | 'edit'; onSave: () => void;
	} = $props();

	let estimate = $state<CostEstimate | null>(null);
	let failed = $state(false);
	const canPrice = $derived(canPriceRecipe(value));

	$effect(() => {
		const wanted = {
			target_seconds: value.target_seconds, every_days: value.every_days,
			videos_per_run: value.videos_per_run, video_resolution: value.video_resolution,
			clip_seconds: value.clip_seconds, clip_buffer_pct: value.clip_buffer_pct, keyframes: value.keyframes
		};
		estimate = null;
		failed = false;
		if (!canPrice) return;
		let current = true;
		const timer = setTimeout(() => {
			fetchEstimate(wanted).then(
				(next) => { if (current) estimate = next; },
				() => { if (current) failed = true; }
			);
		}, 350);
		return () => { current = false; clearTimeout(timer); };
	});
</script>

<aside class="card stack" id="field-estimate">
	<h2>Estimate, with practice mode off</h2>
	{#if estimate}
		<div>
			<p class="price">about <Money usd={estimate.per_video_usd} /></p>
			<p class="muted small">per video</p>
		</div>
		<div class="month"><KeyValueList items={[{ label: 'Per month at this pace', value: `about ${formatMoney(estimate.per_month_usd)}` }]} /></div>
		{#if budget !== null && estimate.per_month_usd > budget}
			<Notice tone="warn">
				That monthly pace is more than your <Money usd={budget} /> budget, so videos would stop before the extra is spent.
				Slow the pace or <a href="/settings">raise the budget in Settings</a>.
			</Notice>
		{/if}
	{:else if failed}
		<p>The estimate could not be worked out just now. The recipe can still be saved.</p>
	{:else}
		<p class="muted small">{canPrice ? 'Working out the estimate…' : 'Fill in the length and pace to see an estimate.'}</p>
	{/if}
	<Button variant="primary" size="lg" class="save" {disabled} onclick={onSave}>
		{busy ? 'Saving…' : mode === 'new' ? 'Save recipe' : 'Save changes'}
	</Button>
	<p class="muted small">
		You can save from any step.
		{#if mode === 'new'}Saved paused: nothing is scheduled until you start the schedule from the recipe page.{/if}
	</p>
	<details>
		<summary class="small">What this includes</summary>
		<p class="muted small">
			Clips and thumbnails are included. Planning and the quality check add a few cents per video.
			{#if value.keyframes}Smooth scenes add start and end pictures at about 7 cents per clip, included above.{/if}
			Clips, pictures and thumbnails are free in practice mode.
		</p>
	</details>
</aside>

<style>
	aside { align-self: start; font-size: var(--text-sm); }
	h2 { font: 600 var(--text-xs)/1.4 var(--font-text); color: var(--ink-muted); margin: 0; }
	p { margin-bottom: 0; }
	.price { font: 600 calc(var(--text-hero) * .7)/1 var(--font-display); letter-spacing: -.02em; }
	.month { border-block: 1px solid var(--line-soft); padding-block: 4px; }
	a { color: inherit; font-weight: 600; }
	aside :global(.save) { width: 100%; }
	summary { cursor: pointer; color: var(--ink-muted); }
</style>
