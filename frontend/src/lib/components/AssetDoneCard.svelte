<script lang="ts">
	import Badge from './ui/Badge.svelte';
	import Button from './ui/Button.svelte';
	import ConfirmDialog from './ui/ConfirmDialog.svelte';
	import Notice from './ui/Notice.svelte';
	import Switch from './ui/Switch.svelte';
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
		totalSteps: number;
		showDone: boolean;
		versions: Record<'appearance' | 'style' | 'voice', number>;
		onChangePart: (part: string) => void;
		onUpdated: (asset: Asset) => void;
	};

	let { pipelineId, asset, totalSteps, showDone, versions, onChangePart, onUpdated }: Props = $props();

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
	const tone = $derived(readiness === 'ready' ? 'ok' : readiness === 'practice-only' ? 'warn' : 'info');

	function pictureFailed(key: string) {
		failed = new Set(failed).add(key);
	}

	async function setUsed(active: boolean) {
		if (busy) return;
		busy = true;
		error = '';
		try {
			const updated = await api.put<Asset>(`/assets/${asset.id}`, {
				...inputFromAsset(asset), active
			});
			onUpdated(updated);
		} catch (caught) {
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
	<section class="card stack done-intro">
		<div>
			<p class="muted small step">Step {totalSteps} of {totalSteps}</p>
			<h1 bind:this={headingEl} tabindex="-1">{showDone ? 'All done' : asset.name}</h1>
			{#if showDone}<p class="lede">{asset.name} is saved to this recipe.</p>
			{:else}<p class="lede">{isCharacter ? 'Character' : 'Setting'}{#if isCharacter && asset.role} · {asset.role}{/if}</p>{/if}
		</div>
		<Notice {tone}>{assetStateLine(asset, practiceState.on)}</Notice>
		{#if error}<Notice tone="error">{error}</Notice>{/if}
		<p class="muted">Choose a step above to change it. Making a picture or voice again costs a few cents with practice mode off.</p>
		<div class="row">
			<Button variant="primary" size="lg" href="/pipelines/{pipelineId}">Back to the recipe</Button>
			<Button href="/pipelines/{pipelineId}/assets/new?kind={asset.kind}&fresh={asset.id}">
				{isCharacter ? 'Add another character' : 'Add another setting'}
			</Button>
		</div>
		<div class="row used">
			<Switch id="used-in-videos" size="sm" label="Used in new videos" checked={asset.active} {busy}
				onchange={(next) => void setUsed(next)} />
			<label for="used-in-videos"><strong>Used in new videos</strong></label>
			{#if busy}<span class="muted small">Saving…</span>{/if}
		</div>
	</section>

	{#snippet picture(key: string | null, version: number, alt: string)}
		{#if key && !failed.has(key)}
			<img class="done-picture" src="/api/media/{key}?v={version}" {alt} onerror={() => pictureFailed(key)} />
			{#if isPracticeKey(key)}<p><Badge tone="needs">Practice picture</Badge></p>{/if}
		{:else if key}
			<p class="muted">The picture has been made, but it could not be shown just now.</p>
		{:else}
			<div class="no-picture">No picture yet</div>
		{/if}
	{/snippet}

	<div class="parts">
	{#if isCharacter}
		<section class="card stack">
			<div class="row-between">
				<h2>Who they are</h2>
				<Button size="sm" disabled={busy} onclick={() => onChangePart('who')}>Change</Button>
			</div>
			{#if asset.role}<p><strong>Role:</strong> {asset.role}</p>{/if}
			{#if asset.description}<p>{asset.description}</p>{:else}<p class="muted">Nothing written yet.</p>{/if}
		</section>

		<section class="card stack">
			<div class="row-between">
				<h2>Picture</h2>
				<Button size="sm" disabled={busy} onclick={() => onChangePart('picture')}>Change</Button>
			</div>
			{@render picture(asset.appearance_key, versions.appearance, `Picture of ${asset.name}`)}
			{#if asset.appearance_prompt}<p class="muted small">{asset.appearance_prompt}</p>{/if}
		</section>

		<section class="card stack">
			<div class="row-between">
				<h2>Outfit and style</h2>
				<Button size="sm" disabled={busy} onclick={() => onChangePart('outfit')}>Change</Button>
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
				<Button size="sm" disabled={busy} onclick={() => onChangePart('voice')}>Change</Button>
			</div>
			{#if asset.voice_sample_key}
				{#if isPracticeVoice(asset.voice_id)}
					<p><Badge tone="needs">Practice sample · plays a test tone</Badge></p>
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
				<Button size="sm" disabled={busy} onclick={() => onChangePart('place')}>Change</Button>
			</div>
			{@render picture(asset.appearance_key, versions.appearance, `Picture of ${asset.name}`)}
			{#if asset.description}<p>{asset.description}</p>{/if}
		</section>
	{/if}

	</div>
	<section class="card">
		<h2>Delete {asset.name}</h2>
		<p class="muted">{isCharacter
			? 'Removes this character, its pictures and its voice. Videos already made, and the money spent on them, are kept.'
			: 'Removes this setting and its picture. Videos already made, and the money spent on them, are kept.'}</p>
		<p><Button variant="danger" disabled={busy} onclick={() => (deleteId = asset.id)}>
			{isCharacter ? 'Delete this character' : 'Delete this setting'}</Button></p>
	</section>
</div>

<ConfirmDialog open={deleteId === asset.id} title={isCharacter ? 'Delete character?' : 'Delete setting?'}
	message={`Delete “${asset.name}”? ${assetDetail} Videos already made are kept.`}
	confirmLabel={isCharacter ? 'Delete character' : 'Delete setting'}
	danger onclose={() => (deleteId = null)} onconfirm={() => void deleteThis()} />

<style>
	h1 { margin: 4px 0 0; overflow-wrap: anywhere; }
	h1:focus { outline: none; }
	p { margin-bottom: 0; }
	.done-intro { padding: 26px; }
	.step { font-weight: 600; }
	.used { padding-top: 16px; border-top: 1px solid var(--line-soft); }
	.parts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--gap-cards); }
	.parts h2 { margin-bottom: 0; }
	.parts audio { max-width: 100%; }
	.parts p { overflow-wrap: anywhere; }
	.done-picture, .no-picture {
		width: min(12rem, 70%); aspect-ratio: 9 / 16; object-fit: cover;
		border-radius: var(--radius-control); border: 1px solid var(--line);
	}
	.no-picture { display: grid; place-items: center; background: var(--bg); color: var(--ink-muted); padding: 8px; }
	@media (width < 580px) {
		.parts { grid-template-columns: minmax(0, 1fr); }
		.done-intro { padding: 18px; }
	}
</style>
