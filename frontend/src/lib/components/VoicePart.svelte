<script lang="ts">
	// The voice part of a character: the words describing it, its own
	// Make button, and a short sample to listen to once it is made.
	import { VOICE_LANGUAGES, isPracticeVoice } from '$lib/assets';
	import Field from './Field.svelte';

	type Props = {
		prompt: string;
		gender: string;
		language: string;
		sampleKey: string | null;
		version?: number;
		voiceId: string | null;
		priceHint: string;
		busy: boolean;
		disabled?: boolean;
		error?: string;
		onMake: () => void;
	};

	let {
		prompt = $bindable(),
		gender = $bindable(),
		language = $bindable(),
		sampleKey,
		version = 0,
		voiceId,
		priceHint,
		busy,
		disabled = false,
		error = '',
		onMake
	}: Props = $props();

	const made = $derived(voiceId !== null || sampleKey !== null);
	const practiceVoice = $derived(isPracticeVoice(voiceId));
	const knownLanguage = $derived(VOICE_LANGUAGES.some((option) => option.code === language));
</script>

<section class="card stack" id="make-voice">
	<div>
		<h2>Voice — how they sound</h2>
		<p class="muted">
			A voice of their own for speaking the narration over the pictures, like a storyteller.
			This part is optional — a character without one can still appear in videos.
		</p>
	</div>

	<Field
		label="Describe the voice"
		help="One or two sentences about lasting things: how old they sound, warm or brisk, any accent. For example, “A warm, curious young woman with a light Irish accent.” Feelings for one line, like cheerful or sad, are chosen when each video is made — leave those out here."
		inputId="input-voice-prompt"
	>
		<textarea
			id="input-voice-prompt"
			bind:value={prompt}
			disabled={busy || disabled}
			placeholder="e.g. A warm, curious young woman with a light Irish accent"
		></textarea>
	</Field>

	<Field
		label="Gender"
		help="You may leave this as Not set and just describe the voice in your own words above."
		inputId="input-voice-gender"
	>
		<select id="input-voice-gender" bind:value={gender} disabled={busy || disabled}>
			<option value="">Not set</option>
			<option value="female">Female</option>
			<option value="male">Male</option>
		</select>
	</Field>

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
		<div class="error-box"><p>{error}</p></div>
	{/if}

	<p class="row">
		<button class="btn btn-primary" disabled={busy || disabled} onclick={onMake}>
			{busy ? 'Making…' : made ? 'Make again' : 'Make'}
		</button>
		<span class="muted small">{priceHint}</span>
	</p>
	<p class="muted small">
		Making the voice again replaces it with a new one made from the words above.
	</p>

	{#if sampleKey}
		<div class="stack">
			{#if practiceVoice}
				<p><span class="badge badge-needs">Practice sample · plays a test tone</span></p>
				<p class="muted small">
					This sample is only a test tone, not the voice. Make the voice again with practice
					mode off to hear the real voice and use it in real videos.
				</p>
			{:else}
				<p>Press play to hear a short sample:</p>
			{/if}
			{#key `${sampleKey}-${version}`}
				<!-- The sample is a short spoken preview; there is no written track for it. -->
				<!-- svelte-ignore a11y_media_has_caption -->
				<audio controls src="/api/media/{sampleKey}?v={version}">
					Your browser cannot play this sound here.
				</audio>
			{/key}
		</div>
	{:else}
		<p class="muted">No voice yet. Describe the voice above, then press Make.</p>
	{/if}
</section>
