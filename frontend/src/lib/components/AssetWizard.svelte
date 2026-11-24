<script lang="ts">
	// The step-by-step maker for one character or setting: one small
	// question per screen, then it moves on. See docs/07-asset-wizard.md.
	// Saving: Next saves the name and the planner's words only; the
	// words for a picture or the voice sit in the form boxes and are
	// saved only by that screen's Make, so saved words match what was made.
	import { replaceState } from '$app/navigation';
	import { api } from '$lib/api';
	import {
		CHANGE_PARTS, composeCharacter, composeSetting, nextStep, SCREENS,
		type Picks, type Screen, type Words
	} from '$lib/assetSteps';
	import { inputFromAsset, isPracticeVoice } from '$lib/assets';
	import AssetDoneCard from '$lib/components/AssetDoneCard.svelte';
	import WizardStep from '$lib/components/WizardStep.svelte';
	import { practiceState, refreshPractice } from '$lib/practice.svelte';
	import type { Asset, AssetInput, AssetKind, Pipeline } from '$lib/types';
	import { onMount, tick } from 'svelte';

	type Aspect = 'appearance' | 'style' | 'voice';
	type Props = { pipelineId: string; assetId?: string; initialKind?: AssetKind };
	let { pipelineId, assetId, initialKind = 'character' }: Props = $props();

	function blankForm(forKind: AssetKind): AssetInput {
		return {
			kind: forKind, name: '', role: '', description: '',
			appearance_prompt: '', style_prompt: '',
			voice_prompt: '', voice_gender: '', voice_language: 'en-US',
			active: true
		};
	}

	// The kind is fixed while this wizard is shown; routes remount it to change.
	// svelte-ignore state_referenced_locally
	let kind = $state<AssetKind>(initialKind);
	// svelte-ignore state_referenced_locally
	let form = $state<AssetInput>(blankForm(initialKind));
	// svelte-ignore state_referenced_locally
	let current = $state(assetId !== undefined ? 'done' : SCREENS[initialKind][0].id);
	let saved = $state<Asset | null>(null);
	let recipeName = $state('');
	let loading = $state(true);
	let loadError = $state('');
	let notice = $state('');
	let saveError = $state('');
	let aspectError = $state('');
	let saving = $state(false);
	let busyAspect = $state<Aspect | ''>('');
	let picks = $state<Picks>({});
	let words = $state<Words>({ traits: '', mood: '' });
	let history = $state<string[]>([]);
	let changePart = $state<string | null>(null);
	let versions = $state<Record<Aspect, number>>({ appearance: 0, style: 0, voice: 0 });
	let headingEl = $state<HTMLHeadingElement | null>(null);
	let timer: ReturnType<typeof setTimeout> | undefined;

	const screens = $derived(SCREENS[kind]);
	const screen = $derived(screens.find((entry) => entry.id === current) ?? screens[0]);
	const totalSteps = $derived(Math.max(...screens.map((entry) => entry.step)));
	const busy = $derived(saving || busyAspect !== '');
	const isChoice = $derived(screen.pick !== undefined);
	const isFirst = $derived(current === 'name-role' || current === 'name-place');
	const ownForScreen = $derived(current === 'traits' || current === 'mood' ? (words[current] ?? '').trim() : '');
	const canNext = $derived(
		isChoice && !busy && ((picks[current] ?? []).length > 0 || ownForScreen !== '') &&
			(!isFirst || form.name.trim() !== '')
	);
	const canBack = $derived(history.length > 0 || changePart !== null);
	const showSkip = $derived(isChoice && (screen.optional || changePart !== null));
	const picturePrice = $derived(practiceState.on ? 'Free in practice mode' : 'About $0.03 each time you make this picture');
	const voicePrice = $derived(practiceState.on ? 'Free in practice mode' : 'A few cents each time you make this voice');

	// Do the words in the make box differ from the saved ones?
	function wordsChanged(): boolean {
		if (!screen.make || !saved) return false;
		if (screen.make === 'voice') {
			return form.voice_prompt !== saved.voice_prompt ||
				form.voice_gender !== saved.voice_gender ||
				form.voice_language !== saved.voice_language;
		}
		if (screen.make === 'style') return form.style_prompt !== saved.style_prompt;
		return form.appearance_prompt !== saved.appearance_prompt;
	}
	const makeChanged = $derived(wordsChanged());

	function cancelAuto() { if (timer !== undefined) { clearTimeout(timer); timer = undefined; } }

	function makePrompt(aspect: Aspect): string {
		if (aspect === 'appearance') return form.appearance_prompt;
		if (aspect === 'style') return form.style_prompt;
		return form.voice_prompt;
	}

	// Compose this visit's picks into the form boxes for the fields
	// the screen being left feeds. Planner words are then saved;
	// picture and voice words wait in their boxes until Make.
	function composeIntoForm(leaving: Screen) {
		if (kind === 'character') {
			const composed = composeCharacter(picks, words);
			if (leaving.feeds.includes('role')) form.role = composed.role;
			if (leaving.feeds.includes('description')) form.description = composed.description;
			if (leaving.feeds.includes('appearance_prompt')) form.appearance_prompt = composed.appearance_prompt;
			if (leaving.feeds.includes('style_prompt')) form.style_prompt = composed.style_prompt;
			if (leaving.feeds.includes('voice_prompt')) form.voice_prompt = composed.voice_prompt;
			if (leaving.feeds.includes('voice_gender')) form.voice_gender = composed.voice_gender;
		} else {
			const composed = composeSetting(picks, words);
			if (leaving.feeds.includes('description')) form.description = composed.description;
			if (leaving.feeds.includes('appearance_prompt')) form.appearance_prompt = composed.appearance_prompt;
		}
	}

	function basePayload(): AssetInput {
		return saved ? inputFromAsset(saved) : blankForm(kind);
	}

	// Creates the asset on the first save and points the address at it.
	async function sendSave(payload: AssetInput): Promise<Asset> {
		if (!payload.name.trim()) throw new Error('Give this a name first.');
		const existing = saved;
		let result: Asset;
		if (existing === null) {
			result = await api.post<Asset>(`/pipelines/${pipelineId}/assets`, payload);
		} else {
			result = await api.put<Asset>(`/assets/${existing.id}`, payload);
		}
		saved = result;
		if (existing === null) replaceState(`/pipelines/${pipelineId}/assets/${result.id}`, {});
		return result;
	}

	// Next saves these words only; picture and voice words in the
	// form boxes are not sent.
	async function savePlannerWords(): Promise<void> {
		const payload = basePayload();
		payload.name = form.name.trim();
		payload.role = form.role;
		payload.description = form.description;
		const result = await sendSave(payload);
		form.name = result.name;
		form.role = result.role;
		form.description = result.description;
	}

	// A quiet planner save on the way to the next screen; false stays put.
	async function trySavePlanner(): Promise<boolean> {
		saving = true;
		try { await savePlannerWords(); return true; }
		catch (caught) {
			saveError = caught instanceof Error ? caught.message : 'Your words could not be saved. Try again.';
			return false;
		}
		finally { saving = false; }
	}

	// Make saves the exact words in its box, then makes from them.
	async function saveMakeWords(aspect: Aspect): Promise<Asset> {
		const payload = basePayload();
		if (saved === null) {
			payload.name = form.name.trim();
			payload.role = form.role;
			payload.description = form.description;
		}
		if (aspect === 'appearance') {
			payload.appearance_prompt = form.appearance_prompt;
		} else if (aspect === 'style') {
			payload.style_prompt = form.style_prompt;
		} else {
			payload.voice_prompt = form.voice_prompt;
			payload.voice_gender = form.voice_gender;
			payload.voice_language = form.voice_language;
		}
		return sendSave(payload);
	}

	function nextTarget(): string {
		if (changePart !== null) {
			const partScreens = CHANGE_PARTS[kind][changePart];
			return partScreens[partScreens.indexOf(current) + 1] ?? 'done';
		}
		return nextStep(kind, current, picks);
	}

	function moveTo(target: string) {
		saveError = '';
		aspectError = '';
		notice = '';
		if (target === 'done') { history = []; changePart = null; current = 'done'; return; }
		history = [...history, current];
		current = target;
	}

	async function goNext() {
		if (busy || current === 'done' || !canNext) return;
		cancelAuto();
		composeIntoForm(screen);
		const target = nextTarget();
		const feedsPlanner = screen.feeds.includes('name') || screen.feeds.includes('role') || screen.feeds.includes('description');
		if (feedsPlanner && !(await trySavePlanner())) return;
		moveTo(target);
	}

	function onPick(selected: string[], autoAdvance: boolean) {
		cancelAuto();
		picks = { ...picks, [current]: selected };
		saveError = '';
		if (!autoAdvance) return;
		if (isFirst && !form.name.trim()) return;
		timer = setTimeout(() => void goNext(), 300);
	}

	function onOwnWords(event: Event) {
		cancelAuto();
		const value = (event.currentTarget as HTMLTextAreaElement).value;
		words = { ...words, [current]: value };
	}

	async function skip() {
		if (busy) return;
		cancelAuto();
		// Skipping step 1 of a Change visit keeps the saved role or kind,
		// but a new name typed there is still saved (rename-only change).
		if (changePart !== null && isFirst && saved) {
			if (form.name.trim() && form.name.trim() !== saved.name) {
				if (!(await trySavePlanner())) return;
			}
		}
		if (isChoice) {
			picks = { ...picks, [current]: [] };
			if (current === 'traits' || current === 'mood') words = { ...words, [current]: '' };
		}
		moveTo(nextTarget());
	}

	// Forget this visit's picks and start again from the saved words.
	function clearVisit() {
		if (saved) form = inputFromAsset(saved);
		picks = {}; words = { traits: '', mood: '' }; history = [];
		saveError = ''; aspectError = ''; notice = '';
	}

	function back() {
		if (busy) return;
		cancelAuto();
		saveError = '';
		aspectError = '';
		notice = '';
		if (history.length > 0) { current = history[history.length - 1]; history = history.slice(0, -1); return; }
		if (changePart !== null && saved) { clearVisit(); changePart = null; current = 'done'; }
	}

	function startChange(part: string) {
		cancelAuto();
		clearVisit();
		changePart = part;
		current = CHANGE_PARTS[kind][part][0];
	}

	// The current result was made from the words in the box; just move on.
	function looksGood() {
		if (busy || !screen.make) return;
		cancelAuto();
		moveTo(nextTarget());
	}

	// Keep the current result and drop the new words in the box.
	function keepCurrent() {
		if (busy || !saved) return;
		cancelAuto();
		form = inputFromAsset(saved);
		moveTo(nextTarget());
	}

	function madeMessage(aspect: Aspect, updated: Asset): string {
		if (aspect === 'voice') {
			if (isPracticeVoice(updated.voice_id)) return 'The practice voice has been made. The sample plays a test tone.';
			return 'The voice has been made. Press play to hear how it sounds.';
		}
		if (aspect === 'style') return 'The style picture has been made.';
		if (updated.kind === 'environment') return 'The look picture has been made.';
		return 'The appearance picture has been made.';
	}

	async function make(aspect: Aspect) {
		if (busy) return;
		aspectError = '';
		notice = '';
		if (!makePrompt(aspect).trim()) {
			const word = kind === 'environment' ? 'look' : aspect;
			aspectError = `Describe the ${word} first.`;
			return;
		}
		busyAspect = aspect;
		let currentSaved: Asset;
		try {
			currentSaved = await saveMakeWords(aspect);
		} catch (caught) {
			aspectError = caught instanceof Error ? caught.message : 'Your words could not be saved. Try again.';
			busyAspect = '';
			return;
		}
		try {
			const updated = await api.post<Asset>(`/assets/${currentSaved.id}/make/${aspect}`);
			saved = updated;
			form = inputFromAsset(updated);
			versions = { ...versions, [aspect]: versions[aspect] + 1 };
			notice = madeMessage(aspect, updated);
		} catch (caught) {
			aspectError = caught instanceof Error ? caught.message : 'That could not be made just now. Try again.';
		} finally { busyAspect = ''; }
	}

	async function load() {
		loading = true;
		try {
			const recipe = await api.get<Pipeline>(`/pipelines/${pipelineId}`);
			recipeName = recipe.name;
			if (assetId !== undefined) {
				const found = (recipe.assets ?? []).find((entry) => entry.id === Number(assetId));
				if (!found) { loadError = 'That character or setting could not be found. It may have been deleted.'; return; }
				saved = found;
				kind = found.kind;
				form = inputFromAsset(found);
				current = 'done';
			}
			loadError = '';
		} catch (caught) {
			loadError = caught instanceof Error ? caught.message : 'This page could not be loaded. Try again.';
		} finally { loading = false; }
	}

	$effect(() => {
		void current;
		void loading;
		void headingEl;
		if (!loading) void tick().then(() => headingEl?.focus());
	});
	onMount(() => { void refreshPractice(); void load(); return cancelAuto; });
</script>

<div class="container stack">
	<p><a href="/pipelines/{pipelineId}">← Back to {recipeName ? `the recipe “${recipeName}”` : 'the recipe'}</a></p>
	{#if loading}<p class="muted">Loading…</p>{/if}
	{#if loadError}
		<div class="error-box">
			<p>{loadError}</p>
			<p><a class="btn btn-small" href="/pipelines/{pipelineId}">Back to the recipe</a></p>
		</div>
	{/if}

	{#if !loading && !loadError}
		{#if current === 'done' && saved}
			<AssetDoneCard {pipelineId} asset={saved} {versions} onChangePart={startChange}
				onUpdated={(updated) => { saved = updated; form = inputFromAsset(updated); }} />
		{:else if current === 'done'}
			<p class="muted">Nothing here yet.</p>
			<p><a class="btn" href="/pipelines/{pipelineId}">Back to the recipe</a></p>
		{:else}
			<div>
				<p class="muted small">Step {screen.step} of {totalSteps}{#if screen.sub} · Voice {screen.sub} of 4{/if}</p>
				<div class="bar-track"><div class="bar-fill" style="width: {(screen.step / totalSteps) * 100}%"></div></div>
			</div>
			<h1 bind:this={headingEl} tabindex="-1">{screen.question}</h1>
			{#if notice}<div class="notice"><p>{notice}</p></div>{/if}
			{#if saveError}<div class="error-box"><p>{saveError}</p></div>{/if}

			<WizardStep {screen} bind:form {picks} {words} {saved} {versions} {busy} {busyAspect}
				{aspectError} {picturePrice} {voicePrice} {onPick} {onOwnWords}
				onConfirm={() => void goNext()} onCancelAuto={cancelAuto} changed={makeChanged}
				onMake={(aspect) => void make(aspect)} onLooksGood={looksGood}
				onKeepCurrent={keepCurrent} onSkip={() => void skip()} />

			<p class="row">
				{#if canBack}<button class="btn" disabled={busy} onclick={back}>← Back</button>{/if}
				{#if isChoice && canNext}<button class="btn btn-primary" disabled={busy} onclick={() => void goNext()}>Next</button>{/if}
				{#if showSkip}
					<button class="linklike" disabled={busy} onclick={() => void skip()}>
						{changePart !== null ? 'Skip — keep what is saved' : 'Skip'}
					</button>
				{/if}
				{#if saving}<span class="muted small">Saving…</span>{/if}
			</p>
		{/if}
	{/if}
</div>

<style>
	h1:focus { outline: none; }
</style>
