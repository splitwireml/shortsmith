<script lang="ts">
	import { replaceState } from '$app/navigation';
	import { onMount } from 'svelte';
	import { api } from '$lib/api';
	import { CHANGE_PARTS, composeCharacter, composeSetting, nextStep, SCREENS, type Picks, type Screen, type Words } from '$lib/assetSteps';
	import { inputFromAsset, isPracticeVoice } from '$lib/assets';
	import { refreshPractice } from '$lib/practice.svelte';
	import type { Asset, AssetInput, AssetKind, Pipeline } from '$lib/types';
	import AssetDoneCard from './AssetDoneCard.svelte';
	import AssetSoFar from './AssetSoFar.svelte';
	import WizardStep from './WizardStep.svelte';
	import Button from './ui/Button.svelte';
	import Icon from './ui/Icon.svelte';
	import Notice from './ui/Notice.svelte';
	import StepTrack from './ui/StepTrack.svelte';

	type Aspect = 'appearance' | 'style' | 'voice';
	let { pipelineId, assetId, initialKind = 'character' }: { pipelineId: string; assetId?: string; initialKind?: AssetKind } = $props();
	const labels = { character: ['Who', 'Like', 'What', 'Age', 'Looks', 'Outfit', 'Voice', 'Done'], environment: ['Place', 'When', 'Mood', 'Picture', 'Done'] };
	const prompts = { appearance: 'appearance_prompt', style: 'style_prompt', voice: 'voice_prompt' } as const;
	function blankForm(kind: AssetKind): AssetInput {
		return { kind, name: '', role: '', description: '', appearance_prompt: '', style_prompt: '',
			voice_prompt: '', voice_gender: '', voice_language: 'en-US', active: true };
	}
	// Routes remount the wizard when its starting identity changes.
	// svelte-ignore state_referenced_locally
	let form = $state(blankForm(initialKind));
	// svelte-ignore state_referenced_locally
	let current = $state(SCREENS[initialKind][0].id);
	let saved = $state.raw<Asset | null>(null);
	let recipeName = $state('');
	let loading = $state(true);
	let loadError = $state('');
	let notice = $state('');
	let saveError = $state('');
	let aspectError = $state('');
	let saving = $state(false);
	let busyAspect = $state<Aspect | ''>('');
	let picks = $state<Picks>({});
	let words = $state<Words>({});
	let history = $state<string[]>([]);
	let changePart = $state<string | null>(null);
	let reached = $state([1]);
	let finished = $state(false);
	let versions = $state({ appearance: 0, style: 0, voice: 0 });
	let timer: ReturnType<typeof setTimeout> | undefined;

	const kind = $derived(form.kind);
	const screens = $derived(SCREENS[kind]);
	const screen = $derived(screens.find((entry) => entry.id === current) ?? screens[0]);
	const busy = $derived(saving || busyAspect !== '');
	const isFirst = $derived(current === screens[0].id);
	const canNext = $derived(!!screen.pick && !busy && (!isFirst || !!form.name.trim()) &&
		((picks[current] ?? []).length > 0 || !!words[current]?.trim()));
	const track = $derived(labels[kind].map((label, index) => ({
		label, state: index + 1 === screen.step ? 'current' as const : reached.includes(index + 1) || finished ? 'done' as const : 'todo' as const,
		disabled: busy || (!finished && !reached.includes(index + 1))
	})));
	const aspect = $derived(screen.make);
	const makeChanged = $derived(!!aspect && !!saved && (form[prompts[aspect]] !== saved[prompts[aspect]] ||
		(aspect === 'voice' && (form.voice_gender !== saved.voice_gender || form.voice_language !== saved.voice_language))));
	const recipeHref = $derived(`/pipelines/${pipelineId}`);

	function cancelAuto() { clearTimeout(timer); }
	function clearMessages() { saveError = aspectError = notice = ''; }

	function composeIntoForm(leaving: Screen) {
		const composed: Partial<AssetInput> = kind === 'character' ? composeCharacter(picks, words) : composeSetting(picks, words);
		for (const field of leaving.feeds) {
			if (field in composed) Object.assign(form, { [field]: composed[field] });
		}
	}
	const plannerFields = () => ({ name: form.name.trim(), role: form.role, description: form.description });

	async function saveFields(fields: Partial<AssetInput>) {
		const existing = saved;
		const payload = { ...(existing ? inputFromAsset(existing) : { ...blankForm(kind), ...plannerFields() }), ...fields };
		if (!payload.name.trim()) throw new Error('Give this a name first.');
		const result = existing ? await api.put<Asset>(`/assets/${existing.id}`, payload)
			: await api.post<Asset>(`${recipeHref}/assets`, payload);
		saved = result;
		if (!existing) replaceState(`${recipeHref}/assets/${result.id}`, {});
		return result;
	}

	async function trySavePlanner() {
		saving = true;
		try {
			const { name, role, description } = await saveFields(plannerFields());
			Object.assign(form, { name, role, description });
			return true;
		} catch (caught) {
			saveError = caught instanceof Error ? caught.message : 'Your words could not be saved. Try again.';
			return false;
		} finally { saving = false; }
	}

	function nextTarget() {
		if (!changePart) return nextStep(kind, current, picks);
		const part = CHANGE_PARTS[kind][changePart];
		return part[part.indexOf(current) + 1] ?? 'done';
	}

	function moveTo(target: string) {
		cancelAuto();
		clearMessages();
		history = target === 'done' ? [] : [...history, current];
		current = target;
		if (!reached.includes(screen.step)) reached = [...reached, screen.step];
		if (target === 'done') { changePart = null; finished = true; }
	}

	async function goNext() {
		if (!canNext) return;
		cancelAuto();
		composeIntoForm(screen);
		const target = nextTarget();
		if (screen.feeds.some((field) => field === 'name' || field === 'role' || field === 'description') && !(await trySavePlanner())) return;
		moveTo(target);
	}

	function onPick(selected: string[], autoAdvance: boolean) {
		cancelAuto();
		picks[current] = selected;
		saveError = '';
		if (autoAdvance && (!isFirst || form.name.trim())) timer = setTimeout(() => void goNext(), 300);
	}

	async function skip() {
		if (busy) return;
		cancelAuto();
		if (changePart && isFirst && saved && form.name.trim() && form.name.trim() !== saved.name && !(await trySavePlanner())) return;
		if (screen.pick) { picks[current] = []; delete words[current]; }
		moveTo(nextTarget());
	}

	function startChange(part: string) {
		if (busy || !saved) return;
		cancelAuto();
		clearMessages();
		form = inputFromAsset(saved);
		picks = {}; words = {}; history = []; changePart = part; current = CHANGE_PARTS[kind][part][0];
	}

	function back() {
		if (busy) return;
		cancelAuto();
		clearMessages();
		const previous = history.pop();
		if (previous) current = previous;
		else if (changePart && saved) {
			form = inputFromAsset(saved);
			picks = {}; words = {};
			moveTo('done');
		}
	}

	function selectStep(index: number) {
		const target = screens.find((entry) => entry.step === index + 1)?.id;
		if (!target || busy) return;
		if (!finished) { if (target !== current && reached.includes(index + 1)) moveTo(target); return; }
		if (target === 'done') {
			if (current === 'done') return;
			if (saved) form = inputFromAsset(saved);
			moveTo(target);
			return;
		}
		const part = Object.keys(CHANGE_PARTS[kind]).find((key) => CHANGE_PARTS[kind][key].includes(target));
		if (part) startChange(part);
	}

	async function make(part: Aspect) {
		if (busy) return;
		aspectError = notice = '';
		const prompt = prompts[part];
		if (!form[prompt].trim()) {
			aspectError = `Describe the ${kind === 'environment' ? 'look' : part} first.`;
			return;
		}
		busyAspect = part;
		let failure = 'Your words could not be saved. Try again.';
		try {
			const voice = part === 'voice' ? { voice_gender: form.voice_gender, voice_language: form.voice_language } : {};
			const entry = await saveFields({ [prompt]: form[prompt], ...voice });
			failure = 'That could not be made just now. Try again.';
			saved = await api.post<Asset>(`/assets/${entry.id}/make/${part}`);
			form = inputFromAsset(saved);
			versions[part] += 1;
			notice = part === 'voice' ? (isPracticeVoice(saved.voice_id)
				? 'The practice voice has been made. The sample plays a test tone.'
				: 'The voice has been made. Press play to hear how it sounds.')
				: `The ${kind === 'environment' ? 'look' : part} picture has been made.`;
		} catch (caught) {
			aspectError = caught instanceof Error ? caught.message : failure;
		} finally { busyAspect = ''; }
	}

	async function load() {
		try {
			const recipe = await api.get<Pipeline>(recipeHref);
			recipeName = recipe.name;
			if (assetId !== undefined) {
				const entry = (recipe.assets ?? []).find((item) => item.id === Number(assetId));
				if (!entry) throw new Error('That character or setting could not be found. It may have been deleted.');
				saved = entry; form = inputFromAsset(entry); moveTo('done');
			}
		} catch (caught) {
			loadError = caught instanceof Error ? caught.message : 'This page could not be loaded. Try again.';
		} finally { loading = false; }
	}
	onMount(() => { void refreshPractice(); void load(); return cancelAuto; });
</script>

<div class="container stack maker">
	<nav aria-label="Breadcrumb"><a href="/pipelines">Recipes</a><Icon name="chevron-right" size={14} />
		<a href={recipeHref}>{recipeName || 'Recipe'}</a><Icon name="chevron-right" size={14} />
		<span>{assetId ? form.name || 'Maker' : kind === 'character' ? 'New character' : 'New setting'}</span>
	</nav>
	{#if loading}<p class="muted">Loading…</p>
	{:else if loadError}<Notice tone="error"><p>{loadError}</p><Button size="sm" href={recipeHref}>Back to the recipe</Button></Notice>
	{:else}
		<StepTrack steps={track} onselect={selectStep} />
		<div class="maker-columns">
			{#if current === 'done' && saved}
				<AssetDoneCard {pipelineId} asset={saved} totalSteps={labels[kind].length} showDone={!assetId} {versions} onChangePart={startChange}
					onUpdated={(entry) => { saved = entry; form = inputFromAsset(entry); }} />
			{:else}
				<WizardStep {screen} totalSteps={labels[kind].length} bind:form {picks} {words} {saved} {versions} {busy} {busyAspect}
					{saving} {notice} {saveError} {aspectError} {canNext} canBack={history.length > 0 || changePart !== null}
					changing={changePart !== null} {recipeHref} {onPick} onOwnWords={(value) => { cancelAuto(); words[current] = value; }}
					onBack={back} onConfirm={() => void goNext()} onCancelAuto={cancelAuto} changed={makeChanged}
					onMake={(part) => void make(part)} onLooksGood={() => moveTo(nextTarget())}
					onKeepCurrent={() => { if (saved) { form = inputFromAsset(saved); moveTo(nextTarget()); } }}
					onSkip={() => void skip()} />
			{/if}
			<AssetSoFar {form} {saved} {picks} {words} pictureVersion={versions.appearance} />
		</div>
	{/if}
</div>

<style>
	.maker { max-width: 1080px; }
	nav { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; color: var(--ink-muted); font-size: var(--text-xs); overflow-wrap: anywhere; }
	nav a { color: inherit; }
	.maker-columns { display: grid; grid-template-columns: minmax(0, 1fr) minmax(245px, 26%); gap: 28px; align-items: start; margin-top: 28px; }
	@media (width <= 860px) { .maker-columns { grid-template-columns: minmax(0, 1fr); gap: var(--gap-cards); margin-top: 16px; } }
</style>
