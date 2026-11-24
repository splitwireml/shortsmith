<script lang="ts">
	// One picture part of a character or a setting: the words for it,
	// its own Make button, and the picture once it has been made.
	import { isPracticeKey } from '$lib/assets';
	import Field from './Field.svelte';

	type Props = {
		id: string;
		title: string;
		intro: string;
		promptLabel: string;
		promptHelp: string;
		placeholder: string;
		inputId: string;
		prompt: string;
		pictureKey: string | null;
		version?: number;
		pictureAlt: string;
		priceHint: string;
		busy: boolean;
		disabled?: boolean;
		error?: string;
		note?: string;
		onMake: () => void;
	};

	let {
		id,
		title,
		intro,
		promptLabel,
		promptHelp,
		placeholder,
		inputId,
		prompt = $bindable(),
		pictureKey,
		version = 0,
		pictureAlt,
		priceHint,
		busy,
		disabled = false,
		error = '',
		note = '',
		onMake
	}: Props = $props();

	let pictureFailed = $state(false);

	// A picture made again gets a fresh chance to load.
	$effect(() => {
		void pictureKey;
		void version;
		pictureFailed = false;
	});
</script>

<section class="card stack" {id}>
	<div>
		<h2>{title}</h2>
		<p class="muted">{intro}</p>
		{#if note}
			<p class="muted small">{note}</p>
		{/if}
	</div>

	<Field label={promptLabel} help={promptHelp} {inputId}>
		<textarea {placeholder} id={inputId} bind:value={prompt} disabled={busy || disabled}></textarea>
	</Field>

	{#if error}
		<div class="error-box"><p>{error}</p></div>
	{/if}

	<p class="row">
		<button class="btn btn-primary" disabled={busy || disabled} onclick={onMake}>
			{busy ? 'Making…' : pictureKey ? 'Make again' : 'Make'}
		</button>
		<span class="muted small">{priceHint}</span>
	</p>

	{#if pictureKey && !pictureFailed}
		<div>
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
		<div class="no-picture">No picture yet</div>
	{/if}
</section>

<style>
	.part-picture {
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
