<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount, tick } from 'svelte';
	import { api, ApiError } from '$lib/api';
	import { blankRecipe, firstInvalidStep, recipeForSave, recipeSteps, stepForField, stepSummaries,
		withSmoothScenes, type RecipeMode, type RecipeStep } from '$lib/recipeSteps';
	import type { PipelineInput, Settings } from '$lib/types';
	import { withVoiceStyle } from '$lib/voiceStyle';
	import EstimateCard from './EstimateCard.svelte';
	import StepStart from './recipe-form/StepStart.svelte';
	import StepIdea from './recipe-form/StepIdea.svelte';
	import StepLook from './recipe-form/StepLook.svelte';
	import StepLength from './recipe-form/StepLength.svelte';
	import StepSchedule from './recipe-form/StepSchedule.svelte';
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';
	import Stepper from './ui/Stepper.svelte';

	let { value = $bindable(), mode, busy = false, cancelHref, pipelineId = null, onSubmit }: {
		value: PipelineInput; mode: RecipeMode; busy?: boolean; cancelHref: string;
		pipelineId?: number | null;
		onSubmit: (value: PipelineInput) => void;
	} = $props();

	let presets = $state.raw<PipelineInput[]>([]);
	let budget = $state<number | null>(null);
	let presetsError = $state('');
	let chosen = $state('');
	let description = $state('');
	let suggesting = $state(false);
	let suggestError = $state('');
	let suggestNotice = $state('');
	let invalid = $state<ReturnType<typeof firstInvalidStep>>(null);
	let panel = $state<HTMLDivElement>();
	// Look pictures made in this visit, kept here so changing steps keeps them.
	// A preset or a suggestion replaces the form but not this visit's pictures
	// or spend: every version stays clickable until the page is left.
	let lookVersions = $state<{ setting: string[]; cast: string[] }>({ setting: [], cast: [] });
	let lookSpend = $state({ count: 0, usd: 0 });
	// A make in flight, per card. Saving and changing steps wait for it, so a
	// finished picture is never left out of the recipe or made twice.
	let lookBusy = $state<{ setting: 'make' | 'change' | null; cast: 'make' | 'change' | null }>(
		{ setting: null, cast: null });

	function noteLookMade(costUsd: number) {
		lookSpend = { count: lookSpend.count + 1, usd: lookSpend.usd + costUsd };
	}

	const locked = $derived(busy || suggesting || lookBusy.setting !== null || lookBusy.cast !== null);
	const steps = $derived(recipeSteps(mode));
	const requested = $derived(page.url.searchParams.get('step') ?? stepForField(page.url.searchParams.get('highlight') ?? ''));
	const index = $derived(Math.max(0, steps.findIndex(({ id }) => id === requested)));
	const step = $derived(steps[index]);
	const next = $derived(steps[index + 1]);
	const previous = $derived(steps[index - 1]);
	const notes = $derived(stepSummaries(value, chosen));
	const track = $derived(steps.map((item, position) => ({
		...item, note: notes[item.id],
		state: position === index ? 'current' as const : position < index ? 'done' as const : 'todo' as const
	})));
	const submitLabel = $derived(mode === 'new' ? 'Save recipe' : 'Save changes');

	onMount(() => {
		void api.get<PipelineInput[]>('/presets').then((items) => (presets = items)).catch(() => {
			presetsError = 'Ready-made recipes could not be loaded. The blank form works just as well.';
		});
		void api.get<Settings>('/settings').then((settings) => (budget = settings.monthly_budget_usd)).catch(() => {});
	});

	async function selectStep(id: string, focus = false) {
		const url = new URL(page.url);
		url.searchParams.set('step', id);
		url.searchParams.delete('highlight');
		await goto(url, { replaceState: true, noScroll: true, keepFocus: true });
		await tick();
		if (focus) panel?.querySelector<HTMLElement>('h2')?.focus();
	}

	function pickPreset(name: string) {
		if (locked) return;
		const preset = presets.find((item) => item.name === name);
		value = preset ? withVoiceStyle(withSmoothScenes(preset)) : blankRecipe();
		chosen = name;
		invalid = null;
		suggestError = '';
		suggestNotice = '';
	}

	async function suggest() {
		const sentence = description.trim();
		if (!sentence || locked) return;
		suggesting = true;
		suggestError = '';
		suggestNotice = '';
		try {
			const filled = await api.post<PipelineInput>('/pipelines/suggest', { description: sentence });
			value = withVoiceStyle(withSmoothScenes(filled));
			chosen = '';
			invalid = null;
			suggestNotice = 'The steps have been filled in. Read through them and change anything that is not quite right before saving.';
		} catch (caught) {
			// 409: the server says what to fix (a missing OpenRouter key).
			suggestError = caught instanceof ApiError && caught.status === 409
				? caught.message
				: 'That shortcut is not available just now. You can still fill in the steps by hand.';
		} finally {
			suggesting = false;
		}
	}

	async function save() {
		if (locked) return;
		invalid = firstInvalidStep(value);
		if (invalid) {
			const { step: target, field } = invalid;
			if (target !== step.id) await selectStep(target);
			await tick();
			document.getElementById(field)?.querySelector<HTMLElement>('input, select, textarea')?.focus();
			return;
		}
		onSubmit(recipeForSave(value));
	}

	function go(id: RecipeStep | undefined) {
		if (!id || locked) return;
		invalid = null;
		void selectStep(id, true);
	}
</script>

<div class="stepper">
	<Stepper steps={track} onselect={(id) => { if (!locked) { invalid = null; void selectStep(id); } }} />
</div>
<div class="layout">
	<form class="card" id={mode === 'new' ? 'recipe-form' : undefined} novalidate
		onsubmit={(event) => { event.preventDefault(); void save(); }}>
		<div class="panel" bind:this={panel}>
			{#if step.id !== 'start'}<h2 tabindex="-1">{step.label}</h2>{/if}
			{#if invalid && step.id === invalid.step}
				<div class="invalid"><Notice tone="error">{invalid.message}</Notice></div>
			{/if}
			<fieldset disabled={locked}>
				{#if step.id === 'start'}
					<StepStart {presets} {chosen} {value} bind:description busy={locked} {suggesting}
						{presetsError} {suggestError} {suggestNotice} onPick={pickPreset} onSuggest={() => void suggest()} />
				{:else if step.id === 'idea'}<StepIdea bind:value />
				{:else if step.id === 'look'}<StepLook bind:value {pipelineId} bind:lookVersions {lookSpend} bind:lookBusy onLookMade={noteLookMade} />
				{:else if step.id === 'length'}<StepLength bind:value />
				{:else}<StepSchedule bind:value />{/if}
			</fieldset>
		</div>
		<footer class="row-between">
			<div class="row">
				{#if previous}
					<Button disabled={locked} onclick={() => go(previous?.id)}>Back</Button>
				{:else}
					<Button href={cancelHref} disabled={locked}>Back</Button>
				{/if}
				<span class="small muted">Step {index + 1} of {steps.length}</span>
			</div>
			{#if next}
				<Button variant="primary" size="lg" disabled={locked} onclick={() => go(next?.id)}>Next: {next.label}</Button>
			{:else}
				<Button variant="primary" size="lg" type="submit" disabled={locked}>{busy ? 'Saving…' : submitLabel}</Button>
			{/if}
		</footer>
	</form>
	<EstimateCard {value} {budget} {mode} {busy} disabled={locked} onSave={() => void save()} />
</div>

<style>
	.stepper :global(ol) { align-items: stretch; }
	.stepper :global(li > button) { height: 100%; }
	.stepper :global(.copy span) { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; }
	.stepper :global(.current .number) { background: var(--ink); color: var(--surface); }
	.stepper :global(.done .number) { border-color: var(--ok-bg); background: var(--ok-bg); color: var(--ok-ink); }
	.layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(264px, 26.4%); align-items: start; gap: 24px; }
	form { display: flex; flex-direction: column; min-height: 560px; padding: 26px; }
	.panel { flex: 1; }
	.panel h2 { margin: 0 0 22px; }
	.invalid { margin-bottom: 16px; }
	fieldset { margin: 0; padding: 0; border: 0; min-width: 0; }
	.panel :global(.recipe-fields) { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr)); column-gap: 20px; }
	.panel :global(:is(input, textarea, select)) { max-width: none; }
	.panel :global(textarea) { min-height: 64px; }
	.panel :global(.setting .control) { flex: 0 0 auto; }
	.panel :global(.switch-help) { margin: -10px 0 18px; font-size: var(--text-xs); }
	.panel :global(.switch-help summary) { cursor: pointer; text-decoration: underline; }
	.panel :global(.switch-help p) { margin: 6px 0 0; }
	footer { padding-top: 18px; margin-top: 22px; border-top: 1px solid var(--line-soft); align-items: center; }
	@media (width <= 860px) { .layout { grid-template-columns: minmax(0, 1fr); gap: var(--gap-cards); } }
	@media (width < 580px) {
		form { min-height: 0; padding: 18px; }
		footer { gap: 12px; }
	}
</style>
