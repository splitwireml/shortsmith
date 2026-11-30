<script lang="ts">
	import { afterNavigate, beforeNavigate, goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api } from '$lib/api';
	import RecipeForm from '$lib/components/RecipeForm.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import { highlightElement } from '$lib/highlight';
	import { recipeInput, stepForField } from '$lib/recipeSteps';
	import type { Pipeline, PipelineInput } from '$lib/types';

	const pipelineId = $derived(page.params.id ?? '');
	const recipeHref = $derived(`/pipelines/${pipelineId}`);
	let value = $state<PipelineInput>();
	let recipeName = $state('');
	let loadedId = $state('');
	let loading = $state(true);
	let saving = $state(false);
	let error = $state('');

	beforeNavigate(({ type, to, cancel }) => {
		if (!value || type !== 'goto' || to?.route.id !== '/pipelines/new') return;
		const highlight = to.url.searchParams.get('highlight') ?? '';
		const step = stepForField(highlight);
		if (step === 'start' || (!step && highlight !== 'field-estimate')) return;
		// Recipe Help also covers this editor. Keep the draft when it points at a field here.
		cancel();
		if (document.getElementById(highlight)) { highlightElement(highlight); return; }
		const url = new URL(page.url);
		url.searchParams.delete('step');
		url.searchParams.set('highlight', highlight);
		queueMicrotask(() => void goto(url, { replaceState: true, noScroll: true }));
	});

	async function load(id: string) {
		loadedId = id;
		loading = true;
		error = '';
		value = undefined;
		try {
			const recipe = await api.get<Pipeline>(`/pipelines/${id}`);
			if (id !== loadedId) return;
			value = recipeInput(recipe);
			recipeName = recipe.name;
		} catch (caught) {
			if (id === loadedId) error = caught instanceof Error ? caught.message : 'This recipe could not be loaded. Try again.';
		} finally {
			if (id === loadedId) loading = false;
		}
	}

	async function save(input: PipelineInput) {
		if (saving) return;
		const href = recipeHref;
		saving = true;
		error = '';
		try {
			await api.put<Pipeline>(href, input);
			if (href === recipeHref) await goto(href);
		} catch (caught) {
			if (href === recipeHref) error = caught instanceof Error ? caught.message : 'Your changes could not be saved. Try again.';
		} finally {
			saving = false;
		}
	}

	afterNavigate(() => { if (pipelineId !== loadedId) void load(pipelineId); });
</script>

<div class="container stack">
	<PageHeader title="Change this recipe" breadcrumb={{ href: recipeHref, label: recipeName || 'Recipe' }}
		lede="Four short steps, in any order. Save changes from any step." />
	{#if loading}<p class="muted">Loading…</p>{/if}
	{#if error}
		<Notice tone="error">{error}</Notice>
		{#if !value}<Button href="/pipelines">Back to all recipes</Button>{/if}
	{/if}
	{#if value}
		{#key loadedId}
			<RecipeForm bind:value mode="edit" busy={saving} cancelHref={recipeHref} pipelineId={Number(pipelineId) || null} onSubmit={save} />
		{/key}
	{/if}
</div>
