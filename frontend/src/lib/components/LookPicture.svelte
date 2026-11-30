<script lang="ts">
	// One look picture card (docs/16-look-pictures.md): the places picture or
	// the sheet of example characters. Every version made in this visit stays
	// below as a thumbnail; the one in use is what saving the recipe keeps.
	import { api } from '$lib/api';
	import { isPracticeKey } from '$lib/assets';
	import Badge from './ui/Badge.svelte';
	import Button from './ui/Button.svelte';
	import Field from './ui/Field.svelte';
	import Notice from './ui/Notice.svelte';
	import Thumb from './ui/Thumb.svelte';

	type Props = {
		kind: 'setting' | 'cast';
		words: string;
		currentKey: string | null;
		versions: string[];
		busyWith: 'make' | 'change' | null;
		artStyle: string;
		priceText: string;
		priceReady: boolean;
		priceFailed: boolean;
		onRetryPrice: () => void;
		pipelineId: number | null;
		onMade: (costUsd: number) => void;
	};

	let {
		kind, words = $bindable(), currentKey = $bindable(), versions = $bindable(),
		busyWith = $bindable(), artStyle, priceText, priceReady, priceFailed, onRetryPrice, pipelineId, onMade
	}: Props = $props();

	const COPY = {
		setting: {
			title: 'Places',
			wordsLabel: 'What kind of places? (optional)',
			wordsHelp: 'The kind of places these videos happen in. One example scene with no people is drawn from these words and “How should it look?”. Leave it empty for a typical place in that look.',
			wordsPlaceholder: 'e.g. cosy forests, small villages',
			makeLabel: 'Make the picture',
			alt: 'Sample place for this recipe',
			changePlaceholder: 'e.g. warmer light'
		},
		cast: {
			title: 'Characters',
			wordsLabel: 'How should the characters vary? (optional)',
			wordsHelp: 'How the six example characters on one sheet should differ from each other. They are examples of the kind of characters these videos have, not named characters of their own.',
			wordsPlaceholder: 'e.g. different ages, a few animals, big round eyes',
			makeLabel: 'Make 6 example characters',
			alt: 'Six example characters for this recipe',
			changePlaceholder: 'e.g. rounder faces'
		}
	} as const;
	const copy = $derived(COPY[kind]);

	let error = $state('');
	let change = $state('');
	let failedSrc = $state<string>();
	let seeded = false;

	// The saved picture is the first version; makes in this visit follow it.
	$effect(() => {
		if (seeded) return;
		seeded = true;
		if (currentKey && !versions.includes(currentKey)) versions = [currentKey, ...versions];
	});

	const noArtStyle = $derived(!artStyle.trim());
	const pictureSrc = $derived(currentKey ? `/api/media/${currentKey}` : undefined);
	const canChange = $derived(!busyWith && priceReady && !noArtStyle && !!currentKey && !!change.trim());

	async function make(fromKey: string | null) {
		if (busyWith) return;
		busyWith = fromKey ? 'change' : 'make';
		error = '';
		try {
			const made = await api.post<{ key: string; cost_usd: number }>('/looks', {
				kind,
				art_style: artStyle,
				words,
				change: fromKey ? change : '',
				from_key: fromKey,
				pipeline_id: pipelineId
			});
			versions = [...versions, made.key];
			currentKey = made.key;
			onMade(made.cost_usd);
			if (fromKey) change = '';
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'The picture could not be made. Try again.';
		} finally {
			busyWith = null;
		}
	}
</script>

<section class="look-card">
	<h4>{copy.title}</h4>

	<Field label={copy.wordsLabel} help={copy.wordsHelp} inputId={`input-look-${kind}-words`}>
		<input id={`input-look-${kind}-words`} bind:value={words} placeholder={copy.wordsPlaceholder} />
	</Field>

	{#if error}
		<Notice tone="error">{error}</Notice>
	{/if}

	<p class="row">
		<Button variant="primary" disabled={!!busyWith || noArtStyle || !priceReady} onclick={() => void make(null)}>
			{busyWith === 'make' ? 'Making…' : copy.makeLabel}
		</Button>
		{#if priceText}<span class="muted small">{priceText}</span>{/if}
		{#if priceFailed}<Button variant="link" size="sm" onclick={onRetryPrice}>Try again</Button>{/if}
	</p>
	{#if noArtStyle}
		<p class="muted small">Describe how the videos should look first.</p>
	{/if}

	{#if pictureSrc && pictureSrc !== failedSrc}
		<div>
			<img
				class="look-picture"
				src={pictureSrc}
				alt={copy.alt}
				onerror={(event) => (failedSrc = event.currentTarget.getAttribute('src') ?? undefined)}
			/>
			{#if isPracticeKey(currentKey)}
				<p><Badge tone="needs">Practice picture</Badge></p>
			{/if}
		</div>
	{:else if currentKey}
		<p class="muted">The picture has been made, but it could not be shown just now.</p>
	{:else}
		<p class="muted">No picture yet.</p>
	{/if}

	{#if currentKey}
		<div class="change">
			<label for={`input-look-${kind}-change`}>Change something</label>
			<div class="row change-row">
				<input
					id={`input-look-${kind}-change`}
					bind:value={change}
					placeholder={copy.changePlaceholder}
					disabled={!!busyWith}
					onkeydown={(event) => {
						if (event.key === 'Enter') {
							event.preventDefault();
							if (canChange && currentKey) void make(currentKey);
						}
					}}
				/>
				<Button disabled={!canChange} onclick={() => currentKey && void make(currentKey)}>
					{busyWith === 'change' ? 'Making…' : 'Change'}
				</Button>
			</div>
			<p class="muted small">Makes a new version from this picture with your change{#if priceReady && priceText} · {priceText}{/if}.</p>
		</div>
	{/if}

	{#if versions.length}
		<div class="versions-block">
			<p class="small versions-label">Versions</p>
			<div class="versions" role="group" aria-label={`${copy.title} versions`}>
				{#each versions as key, index (key)}
					<button
						type="button"
						class="version"
						class:in-use={key === currentKey}
						aria-pressed={key === currentKey}
						aria-label={`Use version ${index + 1}${key === currentKey ? ' (in use)' : ''}`}
						onclick={() => (currentKey = key)}
					>
						<Thumb src={`/api/media/${key}`} alt="" ratio="9/16" width={44} />
						{#if key === currentKey}<span class="small">In use</span>{/if}
					</button>
				{/each}
			</div>
		</div>
	{/if}
</section>

<style>
	.look-card {
		border: 1px solid var(--line);
		border-radius: var(--radius-tile);
		padding: 16px;
		min-width: 0;
	}
	.look-card h4 {
		margin: 0 0 12px;
		font: 600 var(--text-h3)/1.25 var(--font-display);
	}
	.look-card :global(.field) { margin-bottom: 12px; }
	.look-picture {
		width: min(10rem, 60%);
		aspect-ratio: 9 / 16;
		object-fit: contain;
		background: var(--bg);
		border-radius: var(--radius-control);
		border: 1px solid var(--line);
	}
	.change { margin-top: 14px; }
	.change label { display: block; font-weight: 600; margin-bottom: 6px; }
	.change-row { flex-wrap: nowrap; align-items: stretch; }
	.change-row input { flex: 1 1 auto; min-width: 0; }
	.versions-block { margin-top: 14px; }
	.versions-label { font-weight: 600; margin-bottom: 6px; }
	.versions { display: flex; flex-wrap: wrap; gap: 8px; }
	.version {
		display: grid;
		justify-items: center;
		gap: 4px;
		padding: 6px;
		border: 1px solid var(--line-button);
		border-radius: var(--radius-control);
		background: var(--surface);
		cursor: pointer;
	}
	.version.in-use { border-color: var(--ink); border-width: 2px; padding: 5px; }
	@media (width < 420px) {
		.change-row { flex-wrap: wrap; }
	}
</style>
