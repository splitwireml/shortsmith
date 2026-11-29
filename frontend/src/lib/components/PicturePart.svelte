<script lang="ts">
	import Badge from './ui/Badge.svelte';
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';
	// A picture make screen: the words in one sentence, the buttons
	// right under them, then the picture. The exact words sent can be
	// changed under "Fine-tune the words".
	import { isPracticeKey } from '$lib/assets';

	type Props = {
		summary: string;
		prompt: string;
		pictureKey: string | null;
		version?: number;
		pictureAlt: string;
		makeLabel: string;
		newLabel: string;
		changed: boolean;
		priceHint: string;
		busy: boolean;
		disabled?: boolean;
		error?: string;
		note?: string;
		onMake: () => void;
		onLooksGood: () => void;
		onKeepCurrent: () => void;
		onSkip?: () => void;
	};

	let {
		summary, prompt = $bindable(), pictureKey, version = 0, pictureAlt,
		makeLabel, newLabel, changed, priceHint, busy, disabled = false,
		error = '', note = '', onMake, onLooksGood, onKeepCurrent, onSkip
	}: Props = $props();

	let failedSrc = $state<string>();
	const pictureSrc = $derived(pictureKey ? `/api/media/${pictureKey}?v=${version}` : undefined);
</script>

<div class="stack part">
	{#if summary}
		<p>{summary}</p>
	{:else}
		<p class="muted">
			No words yet. Add them under “Fine-tune the words” below, then make the picture.
		</p>
	{/if}
	{#if note}<p class="muted small">{note}</p>{/if}

	{#if error}
		<Notice tone="error">{error}</Notice>
	{/if}

	<p class="row">
		{#if !pictureKey}
			<Button variant="primary" size="lg" disabled={busy || disabled} onclick={onMake}>
				{busy ? 'Making…' : makeLabel}
			</Button>
			{#if onSkip}
				<Button variant="link" disabled={busy || disabled} onclick={onSkip}>Skip</Button>
			{/if}
		{:else if changed}
			<Button variant="primary" size="lg" disabled={busy || disabled} onclick={onMake}>
				{busy ? 'Making…' : newLabel}
			</Button>
			<Button disabled={busy || disabled} onclick={onKeepCurrent}>
				Keep the current one
			</Button>
		{:else}
			<Button variant="primary" size="lg" disabled={busy || disabled} onclick={onLooksGood}>
				Looks good
			</Button>
			<Button disabled={busy || disabled} onclick={onMake}>
				{busy ? 'Making…' : 'Make again'}
			</Button>
		{/if}
		<span class="muted small">{priceHint}</span>
	</p>

	{#if pictureSrc && pictureSrc !== failedSrc}
		<div>
			{#if changed}<p class="muted small">The current picture:</p>{/if}
			<img
				class="part-picture"
				src={pictureSrc}
				alt={pictureAlt}
				onerror={(event) => (failedSrc = event.currentTarget.getAttribute('src') ?? undefined)}
			/>
			{#if isPracticeKey(pictureKey)}
				<p><Badge tone="needs">Practice picture</Badge></p>
			{/if}
		</div>
	{:else if pictureKey}
		<p class="muted">The picture has been made, but it could not be shown just now.</p>
	{:else}
		<p class="muted">No picture yet.</p>
	{/if}

	<details>
		<summary>Fine-tune the words</summary>
		<p class="muted small">
			The exact words sent to make this picture. Change them if you like, then make it again.
		</p>
		<textarea aria-label="Fine-tune the words" bind:value={prompt} disabled={busy || disabled}>
		</textarea>
	</details>
</div>

<style>
	.part p { margin-bottom: 0; }
	.part-picture {
		width: min(10rem, 60%);
		aspect-ratio: 9 / 16;
		object-fit: cover;
		border-radius: var(--radius-control);
		border: 1px solid var(--line);
	}

	summary {
		font-weight: 700;
		cursor: pointer;
		margin-bottom: 0.5rem;
	}
</style>
