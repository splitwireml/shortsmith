<script lang="ts">
	import Badge from './ui/Badge.svelte';
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';
	// The voice make screen: the words in one sentence, the language,
	// the buttons, then a sample to listen to once it is made.
	import { VOICE_LANGUAGES, isPracticeVoice } from '$lib/assets';
	import Field from './ui/Field.svelte';

	type Props = {
		summary: string;
		prompt: string;
		language: string;
		sampleKey: string | null;
		version?: number;
		voiceId: string | null;
		changed: boolean;
		priceHint: string;
		busy: boolean;
		disabled?: boolean;
		error?: string;
		onMake: () => void;
		onLooksGood: () => void;
		onKeepCurrent: () => void;
		onSkip?: () => void;
	};

	let {
		summary, prompt = $bindable(), language = $bindable(), sampleKey,
		version = 0, voiceId, changed, priceHint, busy, disabled = false,
		error = '', onMake, onLooksGood, onKeepCurrent, onSkip
	}: Props = $props();

	const made = $derived(voiceId !== null || sampleKey !== null);
	const practiceVoice = $derived(isPracticeVoice(voiceId));
	const knownLanguage = $derived(
		VOICE_LANGUAGES.some((option) => option.code === language)
	);
</script>

<div class="stack part">
	{#if summary}
		<p>{summary}</p>
	{:else}
		<p class="muted">
			No words yet. Add them under “Fine-tune the words” below, then make the voice.
		</p>
	{/if}
	<p class="muted small">
		A voice of their own for speaking the narration over the pictures, like a storyteller.
		In a recipe where the characters speak, the clip makes their voice on screen from these
		words, and this made voice is used only for narration.
	</p>
	{#if onSkip}
		<p class="muted small">
			These words are saved only when you make the voice. If you skip, they are not saved, and
			in a recipe where the characters speak, a character with no saved voice words gets a
			voice that each video's plan makes up.
		</p>
	{/if}

	<Field
		label="Language"
		help="The language this voice speaks. The words it says come from each video's plan."
		inputId="input-voice-language"
	>
		<select id="input-voice-language" bind:value={language} disabled={busy || disabled}>
			{#each VOICE_LANGUAGES as option (option.code)}
				<option value={option.code}>{option.label}</option>
			{/each}
			{#if !knownLanguage}
				<option value={language}>{language}</option>
			{/if}
		</select>
	</Field>

	{#if error}
		<Notice tone="error">{error}</Notice>
	{/if}

	<p class="row">
		{#if !made}
			<Button variant="primary" size="lg" disabled={busy || disabled} onclick={onMake}>
				{busy ? 'Making…' : 'Make the voice'}
			</Button>
			{#if onSkip}
				<Button variant="link" disabled={busy || disabled} onclick={onSkip}>Skip</Button>
			{/if}
		{:else if changed}
			<Button variant="primary" size="lg" disabled={busy || disabled} onclick={onMake}>
				{busy ? 'Making…' : 'Make the new voice'}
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
	<p class="muted small">
		Making the voice again replaces it with a new one made from the words below.
	</p>

	{#if sampleKey}
		<div class="stack">
			{#if practiceVoice}
				<p><Badge tone="needs">Practice sample · plays a test tone</Badge></p>
				<p class="muted small">
					This sample is only a test tone, not the voice. To hear the real voice and have it
					narrate real videos, make it again with practice mode off. When the characters speak
					on screen, only the saved words are used, so that needs no remake.
				</p>
			{:else if changed}
				<p>Press play to hear the current voice:</p>
			{:else}
				<p>Press play to hear a short sample:</p>
			{/if}
			{#key `${sampleKey}-${version}`}
				<!-- svelte-ignore a11y_media_has_caption -->
				<audio controls src="/api/media/{sampleKey}?v={version}">
					Your browser cannot play this sound here.
				</audio>
			{/key}
		</div>
	{:else}
		<p class="muted">No voice yet.</p>
	{/if}

	<details>
		<summary>Fine-tune the words</summary>
		<p class="muted small">
			The exact words sent to make this voice. Change them if you like, then make it again.
		</p>
		<textarea aria-label="Fine-tune the words" bind:value={prompt} disabled={busy || disabled}>
		</textarea>
	</details>
</div>

<style>
	.part p { margin-bottom: 0; }
	.part audio { max-width: 100%; }
	summary {
		font-weight: 700;
		cursor: pointer;
		margin-bottom: 0.5rem;
	}
</style>
