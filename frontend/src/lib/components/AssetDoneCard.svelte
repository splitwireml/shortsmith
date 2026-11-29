<script lang="ts">
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	// The finished character or setting: its pictures and voice, with
	// a Change button for each part of the step-by-step maker.
	import { goto } from '$app/navigation';
	import { api } from '$lib/api';
	import { assetState, assetStateLine, inputFromAsset, isPracticeKey, isPracticeVoice } from '$lib/assets';
	import { practiceState } from '$lib/practice.svelte';
	import type { Asset } from '$lib/types';
	import { onMount } from 'svelte';

	type Props = {
		pipelineId: string;
		asset: Asset;
		versions: Record<'appearance' | 'style' | 'voice', number>;
		onChangePart: (part: string) => void;
		onUpdated: (asset: Asset) => void;
	};

	let { pipelineId, asset, versions, onChangePart, onUpdated }: Props = $props();

	let busy = $state(false);
	let deleteId = $state<number | null>(null);
	let error = $state('');
	let failed = $state<Set<string>>(new Set());
	let headingEl = $state<HTMLHeadingElement | null>(null);

	// Keyboard focus lands on the card's heading, as on each wizard step.
	onMount(() => headingEl?.focus());

	const readiness = $derived(assetState(asset, practiceState.on));
	const isCharacter = $derived(asset.kind === 'character');
	const assetDetail = $derived(isCharacter ? 'Its pictures and voice will be removed.' : 'Its picture will be removed.');
	const bannerClass = $derived(
		readiness === 'ready' ? 'state-ready' : readiness === 'practice-only' ? 'state-practice' : 'state-not-ready'
	);

	function pictureFailed(key: string) {
		failed = new Set(failed).add(key);
	}

	async function setUsed(input: HTMLInputElement) {
		if (busy) return;
		busy = true;
		error = '';
		try {
			const updated = await api.put<Asset>(`/assets/${asset.id}`, {
				...inputFromAsset(asset), active: input.checked
			});
			onUpdated(updated);
		} catch (caught) {
			input.checked = asset.active;
			error = caught instanceof Error ? caught.message : 'That could not be done just now. Try again.';
		} finally {
			busy = false;
		}
	}

	async function deleteThis() {
		if (busy || deleteId !== asset.id) return;
		busy = true;
		error = '';
		try {
			await api.del(`/assets/${asset.id}`);
			await goto(`/pipelines/${pipelineId}`);
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'This could not be deleted. Try again.';
			busy = false;
		}
	}
</script>

<div class="stack">
	<div>
		<h1 bind:this={headingEl} tabindex="-1">{asset.name}</h1>
		<p class="lede">{isCharacter ? 'Character' : 'Setting'}{#if isCharacter && asset.role} · {asset.role}{/if}</p>
	</div>

	<div class="state-banner {bannerClass}">
		<p><strong>{assetStateLine(asset, practiceState.on)}</strong></p>
	</div>

	{#if error}<div class="error-box"><p>{error}</p></div>{/if}

	{#snippet picture(key: string | null, version: number, alt: string)}
		{#if key && !failed.has(key)}
			<img class="done-picture" src="/api/media/{key}?v={version}" {alt} onerror={() => pictureFailed(key)} />
			{#if isPracticeKey(key)}<p><span class="badge badge-needs">Practice picture</span></p>{/if}
		{:else if key}
			<p class="muted">The picture has been made, but it could not be shown just now.</p>
		{:else}
			<div class="no-picture">No picture yet</div>
		{/if}
	{/snippet}

	{#if isCharacter}
		<section class="card stack">
			<div class="row-between">
				<h2>Who they are</h2>
				<button class="btn btn-small" disabled={busy} onclick={() => onChangePart('who')}>Change</button>
			</div>
			{#if asset.role}<p><strong>Role:</strong> {asset.role}</p>{/if}
			{#if asset.description}<p>{asset.description}</p>{:else}<p class="muted">Nothing written yet.</p>{/if}
		</section>

		<section class="card stack">
			<div class="row-between">
				<h2>Picture</h2>
				<button class="btn btn-small" disabled={busy} onclick={() => onChangePart('picture')}>Change</button>
			</div>
			{@render picture(asset.appearance_key, versions.appearance, `Picture of ${asset.name}`)}
			{#if asset.appearance_prompt}<p class="muted small">{asset.appearance_prompt}</p>{/if}
		</section>

		<section class="card stack">
			<div class="row-between">
				<h2>Outfit and style</h2>
				<button class="btn btn-small" disabled={busy} onclick={() => onChangePart('outfit')}>Change</button>
			</div>
			{#if asset.style_key}
				{@render picture(asset.style_key, versions.style, `Style picture of ${asset.name}`)}
			{:else}
				<p class="muted">No style picture. This part is optional.</p>
			{/if}
			{#if asset.style_prompt}<p class="muted small">{asset.style_prompt}</p>{/if}
		</section>

		<section class="card stack">
			<div class="row-between">
				<h2>Voice</h2>
				<button class="btn btn-small" disabled={busy} onclick={() => onChangePart('voice')}>Change</button>
			</div>
			{#if asset.voice_sample_key}
				{#if isPracticeVoice(asset.voice_id)}
					<p><span class="badge badge-needs">Practice sample · plays a test tone</span></p>
				{:else}
					<p>Press play to hear a short sample:</p>
				{/if}
				{#key `${asset.voice_sample_key}-${versions.voice}`}
					<!-- svelte-ignore a11y_media_has_caption -->
					<audio controls src="/api/media/{asset.voice_sample_key}?v={versions.voice}">
						Your browser cannot play this sound here.
					</audio>
				{/key}
			{:else}
				<p class="muted">No voice. This part is optional.</p>
			{/if}
			{#if asset.voice_prompt}<p class="muted small">{asset.voice_prompt}</p>{/if}
		</section>
	{:else}
		<section class="card stack">
			<div class="row-between">
				<h2>The place</h2>
				<button class="btn btn-small" disabled={busy} onclick={() => onChangePart('place')}>Change</button>
			</div>
			{@render picture(asset.appearance_key, versions.appearance, `Picture of ${asset.name}`)}
			{#if asset.description}<p>{asset.description}</p>{/if}
		</section>
	{/if}

	<section class="card stack">
		<p class="row">
			<input id="used-in-videos" type="checkbox" checked={asset.active} disabled={busy}
				onchange={(event) => void setUsed(event.currentTarget as HTMLInputElement)} />
			<label for="used-in-videos"><strong>Used in new videos</strong></label>
			{#if busy}<span class="muted small">Saving…</span>{/if}
		</p>
		<p class="row">
			<a class="btn btn-primary" href="/pipelines/{pipelineId}">Back to the recipe</a>
			<a class="btn" href="/pipelines/{pipelineId}/assets/new?kind={asset.kind}&fresh={asset.id}">
				{isCharacter ? 'Add another character' : 'Add another setting'}
			</a>
		</p>
	</section>

	<section class="card">
		<h2>Delete {asset.name}</h2>
		<p class="muted">{isCharacter
			? 'Removes this character, its pictures and its voice. Videos already made, and the money spent on them, are kept.'
			: 'Removes this setting and its picture. Videos already made, and the money spent on them, are kept.'}</p>
		<p><button class="btn btn-danger" disabled={busy} onclick={() => (deleteId = asset.id)}>
			{isCharacter ? 'Delete this character' : 'Delete this setting'}</button></p>
	</section>
</div>

<ConfirmDialog open={deleteId === asset.id} title={isCharacter ? 'Delete character?' : 'Delete setting?'}
	message={`Delete “${asset.name}”? ${assetDetail} Videos already made are kept.`}
	confirmLabel={isCharacter ? 'Delete character' : 'Delete setting'}
	danger onclose={() => (deleteId = null)} onconfirm={() => void deleteThis()} />

<style>
	h1:focus {
		outline: none;
	}

	.state-banner {
		border-radius: 10px;
		padding: 0.75rem 1rem;
		border: 1px solid var(--line);
	}

	.state-banner p {
		margin: 0;
	}

	.state-ready {
		background: var(--green-bg);
		border-color: var(--green-ink);
		color: var(--green-ink);
	}

	.state-practice {
		background: var(--amber-bg);
		border-color: var(--amber-line);
		color: var(--amber-ink);
	}

	.state-not-ready {
		background: var(--paper);
	}

	.done-picture {
		width: min(12rem, 70%);
		aspect-ratio: 9 / 16;
		object-fit: cover;
		border-radius: 10px;
		border: 1px solid var(--line);
	}

	.no-picture {
		width: min(12rem, 70%);
		aspect-ratio: 9 / 16;
		border: 1px dashed #9db3a7;
		border-radius: 10px;
		display: flex;
		align-items: center;
		justify-content: center;
		text-align: center;
		color: var(--ink-soft);
		padding: 0.5rem;
	}
</style>
