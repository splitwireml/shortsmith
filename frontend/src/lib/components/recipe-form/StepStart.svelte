<script lang="ts">
	import type { PipelineInput } from '$lib/types';
	import { recipePace } from '$lib/recipeSteps';
	import Button from '../ui/Button.svelte';
	import Field from '../ui/Field.svelte';
	import Notice from '../ui/Notice.svelte';
	import PillGroup from '../ui/PillGroup.svelte';

	let {
		presets, chosen, value, description = $bindable(), busy, suggesting, presetsError,
		suggestError, suggestNotice, onPick, onSuggest
	}: {
		presets: PipelineInput[]; chosen: string; value: PipelineInput; description: string;
		busy: boolean; suggesting: boolean; presetsError: string; suggestError: string; suggestNotice: string;
		onPick: (name: string) => void; onSuggest: () => void;
	} = $props();

	const items = $derived([...presets.map(({ name }) => ({ id: name, label: name })), { id: 'Blank', label: 'Blank' }]);
</script>

<section id="field-presets">
	<h2 tabindex="-1">Start from a ready-made recipe</h2>
	<p class="muted small">Pick the closest one and adjust it, or start blank.</p>
	{#if presetsError}<Notice tone="warn">{presetsError}</Notice>{/if}
	<PillGroup label="Ready-made recipes" {items} selected={chosen} onselect={onPick} />
	{#if chosen && chosen !== 'Blank'}
		<p class="preset">
			<strong>{chosen}</strong> makes {recipePace(value)}, about {value.target_seconds} seconds each{#if value.voice_style === 'narrator'},
				told by {value.narrator_name}{:else if value.voice_style === 'characters'}, with the characters speaking{/if}.
			Every other step is filled in for you to adjust.
		</p>
	{/if}
</section>

<section id="field-describe">
	<Field label="…or describe it in a sentence" inputId="input-describe"
		help="One sentence about the videos you want, such as “short jokes about cats for children”. Shortsmith fills in the form and you correct it."
		hint="Shortsmith fills in every step and you correct it. Filling them in by hand works just as well.">
		<div class="describe">
			<input id="input-describe" bind:value={description} placeholder="e.g. Short jokes about cats for children"
				onkeydown={(event) => { if (event.key === 'Enter') { event.preventDefault(); onSuggest(); } }} />
			<Button disabled={busy || !description.trim()} onclick={onSuggest}>
				{suggesting ? 'Filling in…' : 'Fill in the steps for me'}
			</Button>
		</div>
	</Field>
	{#if suggestNotice}<Notice tone="ok">{suggestNotice}</Notice>{/if}
	{#if suggestError}<Notice tone="error">{suggestError}</Notice>{/if}
</section>

<style>
	h2 { margin-bottom: 4px; }
	#field-describe { margin-top: 18px; padding-top: 18px; border-top: 1px solid var(--line-soft); }
	.preset { margin: 16px 0 0; padding: 14px 16px; background: var(--bg); border-radius: var(--radius-tile); font-size: var(--text-sm); }
	.describe { display: flex; flex-wrap: wrap; gap: 8px; }
	.describe input { flex: 1 1 240px; min-width: 0; max-width: none; }
</style>
