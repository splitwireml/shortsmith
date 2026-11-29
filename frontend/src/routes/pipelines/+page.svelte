<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$lib/api';
	import RecipeCard from '$lib/components/RecipeCard.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import { recipeInput } from '$lib/recipeSteps';
	import { refreshShell } from '$lib/shell.svelte';
	import type { Pipeline, Video } from '$lib/types';

	let recipes = $state.raw<Pipeline[]>([]);
	let loading = $state(true);
	let loadError = $state('');
	let error = $state('');
	let notice = $state('');
	let busy = $state<{ id: number; action: 'run' | 'schedule' } | null>(null);

	async function load() {
		loading = true;
		loadError = '';
		try {
			recipes = await api.get<Pipeline[]>('/pipelines');
		} catch (caught) {
			loadError = caught instanceof Error ? caught.message : 'Your recipes could not be loaded. Try again.';
		} finally {
			loading = false;
		}
	}

	async function act(recipe: Pipeline, action: 'run' | 'schedule') {
		if (busy) return;
		busy = { id: recipe.id, action };
		error = '';
		notice = '';
		try {
			const href = `/pipelines/${recipe.id}`;
			if (action === 'run') {
				await api.post<Video[]>(`${href}/run`, { count: 1, is_test: false });
				void refreshShell();
				notice = `A new video from “${recipe.name}” has been started. See it under Videos.`;
			} else {
				const updated = await api.put<Pipeline>(href, { ...recipeInput(recipe), active: !recipe.active });
				recipes = recipes.map((item) => item.id === updated.id ? updated : item);
				notice = updated.active ? 'The schedule is running.' : 'This recipe is paused.';
			}
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'That could not be done just now. Try again.';
		} finally {
			busy = null;
		}
	}

	onMount(load);
</script>

<div class="container catalog">
	<PageHeader title="Recipes" lede="A recipe is your saved instructions for one kind of video. Every video is made from a recipe.">
		{#snippet actions()}<Button variant="primary" icon="plus" href="/pipelines/new">New recipe</Button>{/snippet}
	</PageHeader>

	{#if notice}<Notice tone="ok">{notice}</Notice>{/if}
	{#if error}<Notice tone="error">{error}</Notice>{/if}
	{#if loadError}<Notice tone="error"><p>{loadError}</p><Button size="sm" onclick={load}>Try again</Button></Notice>{/if}
	{#if loading}<p class="muted">Loading…</p>{/if}

	<div id="recipes-list" class="recipes">
		{#if !loading && !loadError && !recipes.length}
			<section class="card empty">
				<h2>No recipes yet</h2>
				<p>Start from a ready-made recipe like Animals or Facts, describe your idea in one sentence, or fill in the form yourself. It takes a couple of minutes.</p>
				<p><Button href="/pipelines/new">Create your first recipe</Button></p>
				<p class="muted small">Or follow the <a href="/setup">setup guide</a> step by step.</p>
			</section>
		{/if}
		{#each recipes as recipe (recipe.id)}
			<RecipeCard {recipe} busy={busy !== null}
				running={busy?.id === recipe.id && busy.action === 'run'}
				changing={busy?.id === recipe.id && busy.action === 'schedule'}
				onRun={() => void act(recipe, 'run')} onToggle={() => void act(recipe, 'schedule')} />
		{/each}
	</div>
	{#if recipes.length}
		<p class="muted small">A paused recipe does not start videos on its own. Making a video by hand still works.</p>
	{/if}
</div>

<style>
	.catalog { display: grid; gap: var(--gap-section); }
	.recipes { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(340px, 100%), 1fr)); gap: var(--gap-cards); }
	.empty p:last-child { margin: 0; }
</style>
