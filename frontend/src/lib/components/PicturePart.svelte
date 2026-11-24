<script lang="ts">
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

	let pictureFailed = $state(false);

	// A picture made again gets a fresh chance to load.
	$effect(() => {
		void pictureKey;
		void version;
		pictureFailed = false;
	});
</script>

<section class="card stack">
	{#if summary}
		<p>{summary}</p>
	{:else}
		<p class="muted">
			No words yet. Add them under “Fine-tune the words” below, then make the picture.
		</p>
	{/if}
	{#if note}<p class="muted small">{note}</p>{/if}

	{#if error}
		<div class="error-box"><p>{error}</p></div>
	{/if}

	<p class="row">
		{#if !pictureKey}
			<button class="btn btn-primary" disabled={busy || disabled} onclick={onMake}>
				{busy ? 'Making…' : makeLabel}
			</button>
			{#if onSkip}
				<button class="linklike" disabled={busy || disabled} onclick={onSkip}>Skip</button>
			{/if}
		{:else if changed}
			<button class="btn btn-primary" disabled={busy || disabled} onclick={onMake}>
				{busy ? 'Making…' : newLabel}
			</button>
			<button class="btn" disabled={busy || disabled} onclick={onKeepCurrent}>
				Keep the current one →
			</button>
		{:else}
			<button class="btn btn-primary" disabled={busy || disabled} onclick={onLooksGood}>
				Looks good →
			</button>
			<button class="btn" disabled={busy || disabled} onclick={onMake}>
				{busy ? 'Making…' : 'Make again'}
			</button>
		{/if}
		<span class="muted small">{priceHint}</span>
	</p>

	{#if pictureKey && !pictureFailed}
		<div>
			{#if changed}<p class="muted small">The current picture:</p>{/if}
			<img
				class="part-picture"
				src="/api/media/{pictureKey}?v={version}"
				alt={pictureAlt}
				onerror={() => (pictureFailed = true)}
			/>
			{#if isPracticeKey(pictureKey)}
				<p><span class="badge badge-needs">Practice picture</span></p>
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
</section>

<style>
	.part-picture {
		width: min(10rem, 60%);
		aspect-ratio: 9 / 16;
		object-fit: cover;
		border-radius: 10px;
		border: 1px solid var(--line);
	}

	summary {
		font-weight: 700;
		cursor: pointer;
		margin-bottom: 0.5rem;
	}
</style>
