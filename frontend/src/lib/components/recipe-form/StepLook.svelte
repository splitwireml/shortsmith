<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$lib/api';
	import { lookPriceText, lookSpendText, type LookPrice } from '$lib/looks';
	import { practiceState } from '$lib/practice.svelte';
	import type { PipelineInput } from '$lib/types';
	import LookPicture from '../LookPicture.svelte';
	import Field from '../ui/Field.svelte';
	import Switch from '../ui/Switch.svelte';
	import VoiceStyle from '../VoiceStyle.svelte';

	let { value = $bindable(), pipelineId = null, lookVersions = $bindable(), lookSpend, lookBusy = $bindable(), onLookMade }: {
		value: PipelineInput;
		pipelineId?: number | null;
		lookVersions: { setting: string[]; cast: string[] };
		lookSpend: { count: number; usd: number };
		lookBusy: { setting: 'make' | 'change' | null; cast: 'make' | 'change' | null };
		onLookMade: (costUsd: number) => void;
	} = $props();

	let price = $state.raw<LookPrice | null>(null);
	let priceState = $state<'loading' | 'ready' | 'failed'>('loading');
	let priceLoad = 0;
	const priceReady = $derived(priceState === 'ready' && price !== null);
	const priceFailed = $derived(priceState === 'failed');
	const priceText = $derived(priceFailed
		? 'The price could not be checked.'
		: price ? lookPriceText(price) : 'Checking the price…');
	const spendText = $derived(lookSpendText(lookSpend.count, lookSpend.usd));

	// The old price is cleared first, so a stale "free" is never shown while
	// the new one loads (the sidebar can change practice mode on this step).
	async function loadPrice() {
		const load = ++priceLoad;
		price = null;
		priceState = 'loading';
		try {
			const loaded = await api.get<LookPrice>('/looks/price');
			if (load !== priceLoad) return;
			price = loaded;
			priceState = 'ready';
		} catch {
			if (load === priceLoad) priceState = 'failed';
		}
	}

	onMount(() => {
		void loadPrice();
		const refresh = () => void loadPrice();
		window.addEventListener('focus', refresh);
		return () => window.removeEventListener('focus', refresh);
	});

	let lastPractice: boolean | undefined;
	$effect(() => {
		const on = practiceState.on;
		if (lastPractice === undefined) {
			lastPractice = on;
			return;
		}
		if (on !== lastPractice) {
			lastPractice = on;
			void loadPrice();
		}
	});
</script>

<div class="recipe-fields">
	<Field
		label="Kind of video and tone"
		help="The style of telling, such as “gentle explainer” or “silly comedy sketch”, and how it should feel: warm, calm, cheeky."
		hint="The style of telling, and how it should feel: warm, calm, cheeky."
		id="field-genre"
		inputId="input-genre"
	>
		<input id="input-genre" bind:value={value.genre} required placeholder="e.g. Gentle explainer" />
	</Field>

	<Field
		label="How should it look?"
		help="A few words about the pictures, such as “soft friendly cartoon animals in bright colours”. The same look is used in every clip."
		hint="The same look is used in every clip."
		id="field-art-style"
		inputId="input-art-style"
	>
		<textarea id="input-art-style" bind:value={value.art_style} required></textarea>
	</Field>
</div>

<section class="looks">
	<div class="looks-head">
		<h3>Look pictures</h3>
		<div class="row match-row">
			<span id="look-match-label">Videos match these pictures</span>
			<Switch
				id="input-match-look"
				labelledby="look-match-label"
				checked={value.match_look}
				onchange={(on) => (value.match_look = on)}
			/>
		</div>
	</div>
	<p class="muted">
		Two sample pictures every new video is drawn to match. Off: made from the words alone, as before.
	</p>
	<div class="look-grid">
		<LookPicture
			kind="setting"
			bind:words={value.look_setting_words}
			bind:currentKey={value.look_setting_key}
			bind:versions={lookVersions.setting}
			bind:busyWith={lookBusy.setting}
			artStyle={value.art_style}
			{priceText}
			{priceReady}
			{priceFailed}
			onRetryPrice={() => void loadPrice()}
			{pipelineId}
			onMade={onLookMade}
		/>
		<LookPicture
			kind="cast"
			bind:words={value.look_cast_words}
			bind:currentKey={value.look_cast_key}
			bind:versions={lookVersions.cast}
			bind:busyWith={lookBusy.cast}
			artStyle={value.art_style}
			{priceText}
			{priceReady}
			{priceFailed}
			onRetryPrice={() => void loadPrice()}
			{pipelineId}
			onMade={onLookMade}
		/>
	</div>
	{#if spendText || price}
		<p class="muted small looks-foot">
			{#if spendText}{spendText}{#if price} · {/if}{/if}
			{#if price}{price.name} · <a href="/settings?tab=advanced" target="_blank" rel="noreferrer">Change in AI models (opens in a new tab)</a>{/if}
		</p>
	{/if}
</section>

<VoiceStyle bind:value />

<style>
	.looks { margin: 8px 0 20px; }
	.looks-head {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 8px 20px;
	}
	.looks-head h3 { margin: 0; }
	.match-row { flex-wrap: nowrap; font-weight: 600; font-size: var(--text-sm); }
	.look-grid {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: var(--gap-cards);
		align-items: start;
	}
	.looks-foot { margin: 12px 0 0; }
	@media (width < 700px) {
		.look-grid { grid-template-columns: minmax(0, 1fr); }
	}
</style>
