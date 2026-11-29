<script lang="ts">
	import { api } from '$lib/api';
	import { fetchEstimate } from '$lib/estimate';
	import { formatMoney } from '$lib/format';
	import { practiceState, readPracticeSettings } from '$lib/practice.svelte';
	import { shellState } from '$lib/shell.svelte';
	import type { Pipeline } from '$lib/types';
	import Button from '../ui/Button.svelte';
	import Dialog from '../ui/Dialog.svelte';
	import KeyValueList from '../ui/KeyValueList.svelte';
	import Notice from '../ui/Notice.svelte';
	import RadioCards from '../ui/RadioCards.svelte';

	let {
		open, onclose, onstart
	}: {
		open: boolean;
		onclose: () => void;
		onstart: () => void;
	} = $props();

	let recipes = $state.raw<Pipeline[]>([]);
	let estimates = $state<Record<number, number>>({});
	let cap = $state<number | null>(null);
	let selected = $state('');
	let loading = $state(true);
	let busy = $state(false);
	let loadError = $state('');
	let runError = $state('');
	let loadId = 0;

	const options = $derived(recipes.map((recipe) => ({
		id: String(recipe.id),
		label: recipe.name,
		note: `About ${recipe.target_seconds} seconds · ${recipe.video_resolution}`,
		value: estimates[recipe.id] === undefined ? undefined : `about ${formatMoney(estimates[recipe.id])}`
	})));
	const budget = $derived([
		{
			label: "Left in this month's budget",
			value: shellState.month
				? formatMoney(Math.max(0, shellState.month.budget_usd - shellState.month.spent_usd))
				: 'Not available'
		},
		{ label: 'Most one video can spend', value: cap === null ? 'Not available' : formatMoney(cap) }
	]);

	async function load() {
		const id = ++loadId;
		loading = true;
		loadError = '';
		runError = '';
		estimates = {};
		cap = null;
		try {
			const [result, settings] = await Promise.all([
				api.get<Pipeline[]>('/pipelines'),
				readPracticeSettings()
			]);
			if (id !== loadId) return;
			cap = settings.per_video_cap_usd;
			recipes = result;
			selected = result[0] ? String(result[0].id) : '';
			for (const recipe of result) {
				void fetchEstimate(recipe).then((estimate) => {
					if (id === loadId) estimates[recipe.id] = estimate.per_video_usd;
				}).catch(() => {});
			}
		} catch (caught) {
			if (id === loadId) {
				loadError = caught instanceof Error ? caught.message : 'Make a video could not be opened. Try again.';
			}
		} finally {
			if (id === loadId) loading = false;
		}
	}

	$effect(() => {
		if (open) {
			void load();
			return () => { loadId += 1; };
		}
	});

	async function start() {
		if (!selected || loading || loadError || busy) return;
		busy = true;
		runError = '';
		try {
			await api.post(`/pipelines/${selected}/run`, { count: 1, is_test: false });
			onstart();
		} catch (caught) {
			runError = caught instanceof Error ? caught.message : 'The video could not be started. Try again.';
		} finally {
			busy = false;
		}
	}
</script>

<Dialog {open} title="Make a video" {onclose} {busy}>
	<div class="details">
		{#if loading}
			<p class="muted" role="status">Loading recipes…</p>
		{:else if loadError}
			<Notice tone="error">{loadError}</Notice>
			<div><Button size="sm" onclick={load}>Try again</Button></div>
		{:else if options.length}
			<RadioCards items={options} {selected} onselect={(id) => (selected = id)} label="Which recipe?" disabled={busy} />
			<KeyValueList items={budget} sunken />
			{#if practiceState.on}
				<p class="muted">
					Practice mode is on: the new video will use free coloured test clips, not real footage.
					Turn practice mode off in <a href="/settings" onclick={onclose}>Settings</a> to make a real video.
				</p>
			{/if}
			<p class="muted">
				Shortsmith plans it, makes the clips and checks it. It then waits for your approval unless
				the recipe says otherwise.
			</p>
			{#if runError}<Notice tone="error">{runError}</Notice>{/if}
		{:else}
			<p class="muted">Make a recipe before you start a video.</p>
			<div><Button href="/pipelines/new" onclick={onclose}>Make a recipe</Button></div>
		{/if}
	</div>
	{#snippet footer()}
		<div class="actions">
			<Button size="lg" onclick={onclose} disabled={busy} data-dialog-focus>Cancel</Button>
			<Button size="lg" variant="primary" disabled={!selected || loading || !!loadError} aria-disabled={busy || undefined} onclick={start}>
				{busy ? 'Starting…' : 'Make a video now'}
			</Button>
		</div>
	{/snippet}
</Dialog>

<style>
	.details { display: grid; gap: 16px; }
	p { margin: 0; font-size: var(--text-sm); text-wrap: pretty; }
	.actions { display: grid; grid-template-columns: 1fr 2fr; gap: 10px; }
</style>
