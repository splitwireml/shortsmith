<script lang="ts">
	// The body of one wizard screen: the name box and choice chips on
	// choice screens, the picture or voice make card on make screens.
	import { tick } from 'svelte';
	import { practiceState } from '$lib/practice.svelte';
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';
	import type { Screen, Picks, Words } from '$lib/assetSteps';
	import ChoiceChips from '$lib/components/ChoiceChips.svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import PicturePart from '$lib/components/PicturePart.svelte';
	import VoicePart from '$lib/components/VoicePart.svelte';
	import type { Asset, AssetInput } from '$lib/types';

	type Aspect = 'appearance' | 'style' | 'voice';
	type Props = {
		screen: Screen;
		totalSteps: number;
		form: AssetInput;
		picks: Picks;
		words: Words;
		saved: Asset | null;
		versions: Record<Aspect, number>;
		busy: boolean;
		busyAspect: Aspect | '';
		aspectError: string;
		saving: boolean;
		notice: string;
		saveError: string;
		canNext: boolean;
		canBack: boolean;
		changing: boolean;
		recipeHref: string;
		onPick: (selected: string[], autoAdvance: boolean) => void;
		onOwnWords: (value: string) => void;
		onBack: () => void;
		onConfirm: () => void;
		onCancelAuto: () => void;
		changed: boolean;
		onMake: (aspect: Aspect) => void;
		onLooksGood: () => void;
		onKeepCurrent: () => void;
		onSkip: () => void;
	};

	let {
		screen, totalSteps, form = $bindable(), picks, words, saved, versions, busy, busyAspect,
		aspectError, saving, notice, saveError, canNext, canBack, changing, recipeHref,
		onPick, onOwnWords, onBack, onConfirm,
		onCancelAuto, changed, onMake, onLooksGood, onKeepCurrent, onSkip
	}: Props = $props();

	const isFirst = $derived(screen.id === 'name-role' || screen.id === 'name-place');
	const isChoice = $derived(screen.pick !== undefined);
	const showSkip = $derived(isChoice && (screen.optional || changing));
	const picturePrice = $derived(practiceState.on ? 'Free in practice mode' : 'About $0.03 each time you make this picture');
	const voicePrice = $derived(practiceState.on ? 'Free in practice mode' : 'A few cents each time you make this voice');
	let heading: HTMLHeadingElement;

	$effect(() => {
		void screen.id;
		void tick().then(() => heading?.focus());
	});
</script>

<section class="card wizard-card">
	<div>
		<p class="muted small step">Step {screen.step} of {totalSteps}{#if screen.sub} · Voice {screen.sub} of 4{/if}</p>
		<h1 bind:this={heading} tabindex="-1">{screen.question}</h1>
	</div>
	{#if notice}<Notice tone="ok">{notice}</Notice>{/if}
	{#if saveError}<Notice tone="error">{saveError}</Notice>{/if}

{#if isFirst}
	<Field
		label="Name"
		help={form.kind === 'character'
			? 'A short name so you can tell your characters apart, such as “Mira”. Plans for new videos use this name.'
			: 'A short name so you can tell your settings apart, such as “Old library”. Plans for new videos use this name.'}
		inputId="input-asset-name"
	>
		<input id="input-asset-name" bind:value={form.name} required disabled={busy}
			placeholder={form.kind === 'character' ? 'e.g. Mira' : 'e.g. Old library'}
			onkeydown={(event) => { if (event.key === 'Enter') { event.preventDefault(); onConfirm(); } }} />
	</Field>
	<p><strong>{form.kind === 'character' ? 'Role' : 'Kind of place'}</strong></p>
{/if}

{#if isChoice}
	{#key screen.id}
		<ChoiceChips options={screen.options ?? []} pick={screen.pick ?? 'one'} selected={picks[screen.id] ?? []}
			optional={showSkip} hideCustom={screen.id === 'voice-gender'} swatches={screen.id === 'colours'} disabled={busy}
			{onPick} {onConfirm} {onCancelAuto} />
	{/key}
	{#if isFirst && (picks[screen.id] ?? []).length > 0 && !form.name.trim()}
		<p class="muted">Add a name above, then press Next.</p>
	{/if}
	{#if screen.id === 'traits' || screen.id === 'mood'}
		<details>
			<summary>Add your own words</summary>
			<textarea aria-label="Add your own words" value={words[screen.id] ?? ''} disabled={busy} oninput={(event) => onOwnWords(event.currentTarget.value)}></textarea>
		</details>
	{/if}
{:else if screen.make === 'voice'}
	<VoicePart summary={form.voice_prompt} bind:prompt={form.voice_prompt}
		bind:language={form.voice_language} sampleKey={saved?.voice_sample_key ?? null}
		version={versions.voice} voiceId={saved?.voice_id ?? null} {changed}
		priceHint={voicePrice} busy={busyAspect === 'voice'} disabled={busy} error={aspectError}
		onMake={() => onMake('voice')} {onLooksGood} {onKeepCurrent}
		onSkip={screen.optional ? onSkip : undefined} />
{:else if screen.make === 'style'}
	<PicturePart summary={form.style_prompt} bind:prompt={form.style_prompt}
		pictureKey={saved?.style_key ?? null} version={versions.style} {changed}
		pictureAlt={`Style picture of ${saved?.name || form.name || 'this character'}`}
		makeLabel="Make the style picture" newLabel="Make the new picture"
		note={!saved?.appearance_key
			? 'Make the appearance first if you can — the style picture then starts from it, so it is still the same character.'
			: ''}
		priceHint={picturePrice} busy={busyAspect === 'style'} disabled={busy} error={aspectError}
		onMake={() => onMake('style')} {onLooksGood} {onKeepCurrent}
		onSkip={screen.optional ? onSkip : undefined} />
{:else if screen.make}
	<PicturePart summary={form.appearance_prompt} bind:prompt={form.appearance_prompt}
		pictureKey={saved?.appearance_key ?? null} version={versions.appearance} {changed}
		pictureAlt={`Picture of ${saved?.name || form.name || (form.kind === 'character' ? 'this character' : 'this setting')}`}
		makeLabel="Make the picture" newLabel="Make the new picture"
		priceHint={picturePrice} busy={busyAspect === 'appearance'} disabled={busy} error={aspectError}
		onMake={() => onMake('appearance')} {onLooksGood} {onKeepCurrent}
		onSkip={screen.optional ? onSkip : undefined} />
{/if}

	<footer class="row-between">
		<div class="row">
			{#if canBack}<Button disabled={busy} onclick={onBack}>Back</Button>
			{:else}<Button href={recipeHref} disabled={busy}>Back</Button>{/if}
			{#if showSkip}
				<Button variant="link" disabled={busy} onclick={onSkip}>{changing ? 'Skip and keep what is saved' : 'Skip'}</Button>
			{/if}
			{#if saving}<span class="muted small">Saving…</span>{/if}
		</div>
		{#if isChoice}<Button variant="primary" size="lg" disabled={!canNext} onclick={onConfirm}>Next</Button>{/if}
	</footer>
</section>

<style>
	.wizard-card { display: flex; flex-direction: column; gap: 18px; min-height: 460px; padding: 26px; }
	h1 { margin: 4px 0 0; }
	h1:focus { outline: none; }
	p { margin-bottom: 0; }
	.step { font-weight: 600; }
	.wizard-card :global(.field) { margin-bottom: 0; }
	summary { font-weight: 600; cursor: pointer; margin-bottom: 8px; }
	footer { margin-top: auto; padding-top: 18px; border-top: 1px solid var(--line-soft); align-items: center; }
	@media (width < 580px) { .wizard-card { min-height: 0; padding: 18px; } }
</style>
