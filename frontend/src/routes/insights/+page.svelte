<script lang="ts">
	import { insightsPath } from '$lib/analytics';
	import { api } from '$lib/api';
	import LessonRow from '$lib/components/LessonRow.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import PillGroup from '$lib/components/ui/PillGroup.svelte';
	import { lessonGroups } from '$lib/lessons';
	import type { InsightsResponse, Lesson, Pipeline } from '$lib/types';
	import { onMount } from 'svelte';

	let pipelines = $state.raw<Pipeline[]>([]);
	let recipeLoad = $state<'loading' | 'ready' | 'error'>('loading');
	let selectedRecipe = $state('');
	let insights = $state.raw<InsightsResponse | null>(null);
	let loading = $state(true);
	let unavailable = $state('');
	let notice = $state('');
	let actionError = $state<{ id: number; message: string } | null>(null);
	let busy = $state(false);
	let deleteId = $state<number | null>(null);
	let request = 0;

	const recipes = $derived([{ id: '', label: 'All recipes' }, ...pipelines.map(({ id, name }) => ({ id: String(id), label: name }))]);
	const groups = $derived(lessonGroups(insights?.lessons ?? [], pipelines));
	const titles = $derived(new Map((insights?.videos ?? []).map(({ id, title }) => [id, title])));

	async function loadRecipes() {
		recipeLoad = 'loading';
		try {
			pipelines = await api.get<Pipeline[]>('/pipelines');
			recipeLoad = 'ready';
		} catch { recipeLoad = 'error'; }
	}

	async function loadInsights() {
		const latest = ++request;
		loading = true;
		unavailable = '';
		try {
			const data = await api.get<InsightsResponse>(insightsPath(selectedRecipe));
			if (latest === request) insights = data;
		} catch {
			if (latest !== request) return;
			insights = null;
			unavailable = 'Lessons could not be loaded just now. They appear here once videos have been published and their viewer numbers studied, and from notes you leave on videos.';
		} finally {
			if (latest === request) loading = false;
		}
	}

	function select(id: string) {
		if (selectedRecipe === id) return;
		selectedRecipe = id;
		insights = null;
		notice = '';
		actionError = null;
		void loadInsights();
	}

	async function setActive(lesson: Lesson, active: boolean) {
		if (busy) return;
		busy = true;
		notice = '';
		actionError = null;
		try {
			await api.put(`/lessons/${lesson.id}`, { active });
			notice = active ? 'That lesson is in use again.' : 'That lesson is switched off and will not be read when planning.';
			await loadInsights();
		} catch (caught) {
			actionError = { id: lesson.id, message: caught instanceof Error ? caught.message : 'That lesson could not be changed just now. Try again in a moment.' };
		} finally { busy = false; }
	}

	async function deleteLesson(id: number | null) {
		if (busy || id === null) return;
		busy = true;
		notice = '';
		actionError = null;
		try {
			await api.del(`/lessons/${id}`);
			notice = 'That lesson has been deleted.';
			await loadInsights();
		} catch (caught) {
			actionError = { id, message: caught instanceof Error ? caught.message : 'That lesson could not be deleted just now. Try again in a moment.' };
		} finally { busy = false; }
	}

	onMount(() => {
		void loadInsights();
		void loadRecipes();
	});
</script>

<div class="container container-form lessons">
	<PageHeader title="Lessons" lede="Short sentences Shortsmith has learned, from your words and from viewer numbers. They are read every time a new video is planned." />
	<PillGroup id="insights-recipe" label="Show one recipe" items={recipes} selected={selectedRecipe} onselect={select} />
	{#if recipeLoad === 'error'}<Notice tone="error"><p>Recipes could not be loaded.</p><Button size="sm" onclick={loadRecipes}>Try again</Button></Notice>{/if}
	{#if notice}<Notice tone="ok">{notice}</Notice>{/if}
	{#if unavailable}<Notice tone="error">{unavailable}</Notice>{/if}
	<section id="lessons" aria-label="What has been learned">
		{#if loading}<p class="muted">Loading…</p>{/if}
		{#if insights && recipeLoad === 'ready' && !groups.length}
			<Notice>No lessons yet. Leave a note on a video — your exact words become a lesson straight away.
				Lessons from viewer numbers appear once published videos are a few days old.</Notice>
		{/if}
		{#each groups as group (group.id)}
			<section>
				<div class="row-between heading"><h2>{group.name}</h2><span class="muted small">{group.inUse} of 10 in use</span></div>
				<div class="card">
					{#each group.lessons as lesson (lesson.id)}
						<LessonRow {lesson} {busy} videoTitle={lesson.video_id !== null ? titles.get(lesson.video_id) : undefined}
							error={actionError?.id === lesson.id ? actionError.message : undefined}
							ontoggle={(next) => setActive(lesson, next)} ondelete={() => (deleteId = lesson.id)} />
					{/each}
				</div>
			</section>
		{/each}
	</section>
	<p class="muted small footnote">At most ten lessons are in use for each recipe at a time. Leave a note on any video and your exact words become a lesson straight away.
		<a href="/analytics">See how published videos did</a></p>
</div>

<ConfirmDialog open={deleteId !== null} title="Delete lesson?" message="Delete this lesson for good?"
	confirmLabel="Delete lesson" danger onclose={() => (deleteId = null)} onconfirm={() => void deleteLesson(deleteId)} />

<style>
	.lessons, #lessons { display: grid; gap: 22px; }
	.heading { align-items: baseline; margin-bottom: 8px; }
	h2 { font-size: var(--text-h3); margin: 0; }
	.card { padding: 0 20px; }
	.card :global(article + article) { border-top: 1px solid var(--line-soft); }
	.footnote a { color: var(--ink); font-weight: 600; }
	@media (width < 860px) { .card { padding-inline: 14px; } }
</style>
