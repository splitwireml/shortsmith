<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api } from '$lib/api';
	import SystemChecks from '$lib/components/SystemChecks.svelte';
	import YoutubeConnect from '$lib/components/YoutubeConnect.svelte';
	import Badge from '$lib/components/ui/Badge.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import InputAffix from '$lib/components/ui/InputAffix.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import Stepper from '$lib/components/ui/Stepper.svelte';
	import { practiceState, readPracticeSettings, setPractice } from '$lib/practice.svelte';
	import { refreshShell } from '$lib/shell.svelte';
	import { setupStep, setupSteps } from '$lib/settingsTabs';
	import type { Pipeline, Settings, StatusResponse, Video, YoutubeStatus } from '$lib/types';
	import { onMount, tick } from 'svelte';
	const STORE_KEY = 'shortsmith-setup';
	let remembered = $state(0);
	let skipped = $state<number[]>([]);
	let restored = $state(false);
	let status = $state.raw<StatusResponse | null>(null);
	let youtube = $state.raw<YoutubeStatus | null>(null);
	let pipelines = $state.raw<Pipeline[]>([]);
	let budget = $state<number | undefined>(30);
	let budgetConfirmed = $state(false);
	let selectedRecipe = $state('');
	let practiceVideoId = $state<number | null>(null);
	let busy = $state('');
	let message = $state('');
	let error = $state('');
	let loading = $state(true);
	let heading: HTMLHeadingElement;
	const step = $derived(setupStep(page.url.searchParams.get('step'), remembered));
	const coreChecks = $derived(status?.checks.filter((check) => check.name !== 'youtube') ?? []);
	const dones = $derived([
		status !== null && coreChecks.every((check) => check.ok),
		Boolean(youtube?.connected && !youtube.needs_reconnect), pipelines.length > 0,
		budgetConfirmed, practiceVideoId !== null
	]);
	const steps = $derived(setupSteps.map((label, i) => ({
		id: String(i + 1), label,
		state: i === step ? 'current' as const : dones[i] ? 'done' as const : 'todo' as const,
		note: i === step ? 'You are here' : dones[i] ? 'Done' : skipped.includes(i)
			? i === 1 ? 'Skipped, optional for practice' : 'Skipped' : 'To do'
	})));

	onMount(() => {
		try {
			const saved = JSON.parse(sessionStorage.getItem(STORE_KEY) ?? 'null');
			if (Number.isInteger(saved?.step)) remembered = Math.min(4, Math.max(0, saved.step));
			if (Array.isArray(saved?.skipped)) skipped = saved.skipped.filter(Number.isInteger);
			budgetConfirmed = saved?.budgetConfirmed === true;
		} catch { /* The address still works when storage is unavailable. */ }
		if (page.url.searchParams.get('saved') === 'recipe') {
			message = 'Recipe saved. It is paused, so nothing is scheduled yet. Next, set your budget.';
		}
		restored = true;
		void load();
	});

	$effect(() => {
		if (!restored) return;
		const saved = JSON.stringify({ step, skipped, budgetConfirmed });
		try { sessionStorage.setItem(STORE_KEY, saved); } catch { /* The address still works. */ }
	});

	async function load() {
		loading = true;
		const [checks, settings, recipes, videos, channel] = await Promise.all([
			api.get<StatusResponse>('/status').catch(() => null), readPracticeSettings().catch(() => null),
			api.get<Pipeline[]>('/pipelines').catch(() => []), api.get<Video[]>('/videos').catch(() => []),
			api.get<YoutubeStatus>('/youtube/status').catch(() => null)
		]);
		status = checks;
		if (settings) budget = settings.monthly_budget_usd;
		pipelines = recipes;
		if (!selectedRecipe && recipes[0]) selectedRecipe = String(recipes[0].id);
		const tests = videos.filter((video) => video.is_test);
		practiceVideoId ??= (tests.filter((video) => String(video.pipeline_id) === selectedRecipe).at(-1) ?? tests.at(-1))?.id ?? null;
		youtube = channel;
		loading = false;
	}

	async function select(index: number, keepMessage = false) {
		if (index < 0 || index >= setupSteps.length) return;
		if (!keepMessage) message = '';
		error = '';
		const url = new URL(page.url);
		url.searchParams.set('step', String(index + 1));
		url.searchParams.delete('saved');
		await goto(url, { replaceState: true, noScroll: true, keepFocus: true });
		remembered = index;
	}
	async function jump(id: string) {
		if (busy) return;
		await select(Number(id) - 1);
		await tick();
		heading?.focus({ preventScroll: true });
		heading?.scrollIntoView({ block: 'start' });
	}
	async function skip() {
		if (busy) return;
		if (!skipped.includes(step)) skipped = [...skipped, step];
		if (step === 4) await finish();
		else await select(step + 1);
	}

	async function finish() {
		if (busy) return;
		busy = 'finish';
		try {
			await api.put<Settings>('/settings', { onboarding_done: true });
			void refreshShell();
		} catch { /* The guide can still be reopened at any time. */ }
		await goto('/');
	}

	async function saveBudget(event: SubmitEvent) {
		event.preventDefault();
		if (busy || budget === undefined) return;
		busy = 'budget';
		error = message = '';
		try {
			await api.put<Settings>('/settings', { monthly_budget_usd: budget });
			void refreshShell();
			budgetConfirmed = true;
			message = 'Budget saved. Shortsmith stops before spending past it.';
			await select(4, true);
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'The budget could not be saved. Try again.';
		} finally { busy = ''; }
	}

	async function makePractice() {
		if (!selectedRecipe || busy) return;
		busy = 'practice';
		error = message = '';
		// Never queue a real video from the practice guide.
		try {
			let confirmed = await api.get<Settings>('/settings');
			if (!confirmed.practice_mode) confirmed = await api.put<Settings>('/settings', { practice_mode: true });
			if (!confirmed.practice_mode) throw new Error('practice mode is off');
			setPractice(true);
		} catch {
			error = 'Practice mode could not be confirmed, so no video was started. Open Settings, make sure practice mode is on, then try again.';
			busy = '';
			return;
		}
		try {
			const queued = await api.post<Video[]>(`/pipelines/${selectedRecipe}/run`, { count: 1, is_test: true });
			void refreshShell();
			practiceVideoId = queued[0]?.id ?? null;
			message = 'Your practice video has been started.';
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'The practice video could not be started. Try again.';
		} finally { busy = ''; }
	}
</script>

<div class="container guide">
	<PageHeader title="Setup guide" lede="Five short steps. Skip anything you like, or jump to any step. This guide can be reopened at any time." />
	{#if message}<Notice tone="ok">{message}</Notice>{/if}
	{#if error}<Notice tone="error">{error}</Notice>{/if}
	<div class="layout">
		<nav id="setup-steps" aria-label="Setup progress">
			<Stepper {steps} direction="column" onselect={jump} />
		</nav>
		<form class="card step-card" onsubmit={saveBudget}>
			<p class="small muted step-count">Step {step + 1} of {setupSteps.length}</p>
			<h2 bind:this={heading} tabindex="-1">{setupSteps[step]} {#if step === 1}<Badge tone="needs">Optional for practice</Badge>{/if}</h2>
			<div class="content">
				{#if step === 0}
					<p>These three are what practice needs. YouTube is the next step and is optional for practice.</p>
					{#if status}<SystemChecks checks={coreChecks} />
					{:else if loading}<p class="muted">Loading…</p>
					{:else}<Notice tone="error">The checks could not be loaded. Make sure the app is still running, then try again.</Notice>{/if}
					<div><Button disabled={loading} onclick={load}>Check again</Button></div>
				{:else if step === 1}
					<p>Connecting lets Shortsmith upload videos you approve and collect their viewer numbers.
						You can skip this and connect later in Settings. Making and practising with videos works without it.</p>
					<YoutubeConnect disabled={busy !== ''} onChange={(next) => (youtube = next)} />
					<p class="muted small">Sign in with the Google account that owns your channel.</p>
				{:else if step === 2}
					<p>A channel recipe is your saved instructions for one kind of video. Start from a ready-made one, describe your idea in a sentence, or fill in the steps yourself. New recipes are saved paused, so saving one spends nothing.</p>
					{#if pipelines.length}
						<Notice tone="ok">You already have {pipelines.length} {pipelines.length === 1 ? 'recipe' : 'recipes'}:
							<strong>{pipelines.map(({ name }) => name).join(', ')}</strong>.</Notice>
					{/if}
					<div class="row">
						<Button href="/pipelines/new?from=setup">{pipelines.length ? 'Create another recipe' : 'Create a recipe'}</Button>
						{#if !pipelines.length}<Button disabled={loading} onclick={load}>I have made one — check again</Button>{/if}
					</div>
				{:else if step === 3}
					<p>The monthly budget is the most Shortsmith may spend in a month. Before any paid step it checks first, so nothing is spent past your limit.</p>
					<div class="budget">
						<Field label="Monthly budget" inputId="setup-budget" help="Shortsmith checks this amount before any paid step.">
							<InputAffix id="setup-budget" prefix="$" type="number" min="0" step="1" required bind:value={budget} />
						</Field>
					</div>
					<p class="muted small">Thirty dollars makes roughly a dozen half-minute videos. You can change this at any time in Settings, where there is also a most-one-video limit.</p>
				{:else}
					<p>A practice video has a real plan but free coloured test clips, and nothing is uploaded. Writing the plan and checking it cost a few cents. It is the safe way to see the whole journey: planning, making, checking, then your approval.</p>
					{#if loading}<p class="muted">Loading…</p>
					{:else if !pipelines.length}<p>You need a recipe first. Go back to step 3, or <a href="/pipelines/new?from=setup">create one now</a>.</p>
					{:else}
						{#if practiceState.known && !practiceState.on}<p>Practice mode is off just now. Pressing the button below turns it back on first.</p>{/if}
						<div class="recipe"><Field label="Which recipe?" inputId="setup-recipe" help="The video follows this recipe, but uses free test clips.">
							<select id="setup-recipe" bind:value={selectedRecipe}>
								{#each pipelines as recipe (recipe.id)}<option value={String(recipe.id)}>{recipe.name}</option>{/each}
							</select>
						</Field></div>
						<div class="row">
							<Button variant="primary" size="lg" disabled={!!busy || !selectedRecipe} onclick={makePractice}>{busy === 'practice' ? 'Starting…' : 'Make a practice video'}</Button>
							{#if practiceVideoId}<Button href="/videos/{practiceVideoId}">View your practice video</Button>{/if}
						</div>
						{#if practiceVideoId}<p class="muted small">It moves from planning to “Needs you” on its own. Watch it there, then approve, reject or leave a note.</p>{/if}
					{/if}
				{/if}
			</div>
			<footer class="row-between">
				<div class="row"><Button size="lg" disabled={step === 0 || !!busy} onclick={() => select(step - 1)}>Back</Button>
					<Button variant="link" disabled={!!busy} onclick={skip}>Skip this step</Button></div>
				{#if step === 3}<Button type="submit" variant="primary" size="lg" disabled={!!busy || loading}>{busy === 'budget' ? 'Saving…' : 'Save budget and continue'}</Button>
				{:else if step === 4}<Button variant="primary" size="lg" disabled={!!busy} onclick={finish}>{busy === 'finish' ? 'Finishing…' : 'Finish and go home'}</Button>
				{:else}<Button variant="primary" size="lg" onclick={() => select(step + 1)}>Next</Button>{/if}
			</footer>
		</form>
	</div>
	<div><Button variant="link" disabled={!!busy} onclick={finish}>Skip the whole guide for now</Button></div>
</div>

<style>
	.guide { max-width: 1040px; display: grid; gap: 24px; }
	.layout { display: grid; grid-template-columns: 260px minmax(0, 1fr); gap: var(--gap-section); align-items: start; }
	.step-card { display: flex; flex-direction: column; min-height: 440px; padding: 26px; gap: 10px; }
	.step-count { font-weight: 600; margin-bottom: 8px; }
	h2 { font-size: var(--text-panel); margin: 0; }
	.content { display: grid; gap: 14px; color: var(--ink-2); margin-bottom: 10px; }
	.content p { margin: 0; }
	.budget { max-width: 320px; }
	.recipe { max-width: 360px; }
	footer { margin-top: auto; padding-top: 18px; border-top: 1px solid var(--line-soft); }
	@media (width < 860px) {
		.layout { display: flex; flex-direction: column-reverse; align-items: stretch; gap: 16px; }
		.step-card { min-height: auto; padding: 16px; }
	}
</style>
