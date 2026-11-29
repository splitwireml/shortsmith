<script lang="ts">
	import { beforeNavigate, goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api } from '$lib/api';
	import RecipeForm from '$lib/components/RecipeForm.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import { blankRecipe } from '$lib/recipeSteps';
	import { refreshShell } from '$lib/shell.svelte';
	import type { Pipeline, PipelineInput } from '$lib/types';

	const fromSetup = $derived(page.url.searchParams.get('from') === 'setup');
	let value = $state(blankRecipe());
	let saving = $state(false);
	let error = $state('');

	beforeNavigate(({ type, to, cancel }) => {
		if (!fromSetup || type !== 'goto' || to?.route.id !== '/pipelines/new' ||
			!to.url.searchParams.has('highlight') || to.url.searchParams.has('from')) return;
		// Help links between steps should return to setup just like the step buttons do.
		const url = new URL(to.url);
		url.searchParams.set('from', 'setup');
		cancel();
		queueMicrotask(() => void goto(url));
	});

	async function save(input: PipelineInput) {
		if (saving) return;
		saving = true;
		error = '';
		try {
			const created = await api.post<Pipeline>('/pipelines', input);
			void refreshShell();
			await goto(fromSetup ? '/setup?step=budget&saved=recipe' : `/pipelines/${created.id}`);
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'The recipe could not be saved. Try again.';
		} finally {
			saving = false;
		}
	}
</script>

<div class="container stack">
	<PageHeader title="Create a recipe" breadcrumb={{ href: '/pipelines', label: 'Recipes' }}
		lede="Five short steps, in any order. A new recipe is saved paused, so saving never starts spending." />
	{#if error}<Notice tone="error">{error}</Notice>{/if}
	<RecipeForm bind:value mode="new" busy={saving} cancelHref={fromSetup ? '/setup?step=recipe' : '/pipelines'} onSubmit={save} />
</div>
