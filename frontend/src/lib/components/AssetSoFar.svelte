<script lang="ts">
	import type { Picks, Words } from '$lib/assetSteps';
	import { practiceState } from '$lib/practice.svelte';
	import type { Asset, AssetInput } from '$lib/types';
	import KeyValueList from './ui/KeyValueList.svelte';
	import Thumb from './ui/Thumb.svelte';

	let { form, saved, picks, words, pictureVersion }: {
		form: AssetInput; saved: Asset | null; picks: Picks; words: Words; pictureVersion: number;
	} = $props();

	function answers(...screens: string[]) {
		return screens.flatMap((screen) => [...(picks[screen] ?? []), words[screen]?.trim()]).filter(Boolean).join(', ');
	}

	const isCharacter = $derived(form.kind === 'character');
	const items = $derived((isCharacter ? [
		{ label: 'Role', value: answers('name-role') || form.role },
		{ label: 'What they are like', value: answers('traits') || form.description },
		{ label: 'What they are', value: answers('what') },
		{ label: 'How old they look', value: answers('age') },
		{ label: 'Looks', value: answers('looks') || (!answers('what', 'age') ? saved?.appearance_prompt : '') },
		{ label: 'Outfit', value: answers('outfit', 'colours') || saved?.style_prompt },
		{ label: 'Voice', value: answers('voice-gender', 'voice-age', 'voice-sound', 'voice-pace') || saved?.voice_prompt }
	] : [
		{ label: 'Kind of place', value: answers('name-place') || (!answers('light', 'mood') ? form.description : '') },
		{ label: 'When', value: answers('light') },
		{ label: 'Mood', value: answers('mood') }
	]).flatMap(({ label, value }) => value ? [{ label, value }] : []));
</script>

<aside class="card stack">
	<h2>{form.name.trim() || (isCharacter ? 'Character' : 'Setting')} so far</h2>
	{#if saved?.appearance_key}
		<Thumb src="/api/media/{saved.appearance_key}?v={pictureVersion}" alt={`Picture of ${form.name}`} ratio="4/3" width="100%" />
	{/if}
	{#if items.length}
		<KeyValueList {items} />
	{:else}
		<p class="small muted">Your answers will appear here.</p>
	{/if}
	<p class="small muted">{practiceState.on ? 'Free in practice mode.' : isCharacter
		? 'The picture and the voice cost a few cents each to make, with practice mode off.'
		: 'The picture costs about $0.03 to make, with practice mode off.'}</p>
</aside>

<style>
	h2 { font: 600 var(--text-xs)/1.4 var(--font-text); color: var(--ink-muted); margin: 0; }
	h2, aside :global(dd) { overflow-wrap: anywhere; }
	p { margin-bottom: 0; }
</style>
