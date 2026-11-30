<script lang="ts">
	import { afterNavigate, goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { api } from '$lib/api';
	import CharactersAndSettings from '$lib/components/CharactersAndSettings.svelte';
	import StatusBadge from '$lib/components/StatusBadge.svelte';
	import Badge from '$lib/components/ui/Badge.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import ConfirmDialog from '$lib/components/ui/ConfirmDialog.svelte';
	import Field from '$lib/components/ui/Field.svelte';
	import KeyValueList from '$lib/components/ui/KeyValueList.svelte';
	import Money from '$lib/components/ui/Money.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import Thumb from '$lib/components/ui/Thumb.svelte';
	import { isPracticeKey } from '$lib/assets';
	import { fetchEstimate, type CostEstimate } from '$lib/estimate';
	import { timeAgo } from '$lib/format';
	import { charactersAllowed } from '$lib/providers';
	import { recipeFacts, recipeInput, recipePace, recipeState } from '$lib/recipeSteps';
	import { refreshShell } from '$lib/shell.svelte';
	import type { Pipeline, Settings, Video } from '$lib/types';
	const pipelineId = $derived(page.params.id ?? '');
	let pipeline = $state.raw<Pipeline | null>(null);
	let videos = $state.raw<Video[]>([]);
	let scheduleEstimate = $state.raw<CostEstimate | null>(null);
	let loading = $state(true);
	let loadError = $state('');
	let notice = $state('');
	let actionError = $state('');
	let busy = $state('');
	let deleteId = $state('');
	let testCount = $state(1);
	let charactersBlocked = $state(false);
	let loadedId = '';
	let request = 0;

	async function load(silent = false) {
		const id = pipelineId;
		const version = ++request;
		if (!silent) {
			loadedId = id;
			loading = true;
			pipeline = scheduleEstimate = null;
			videos = [];
			loadError = actionError = notice = deleteId = '';
		}
		try {
			const [recipe, rows] = await Promise.all([
				api.get<Pipeline>(`/pipelines/${id}`),
				api.get<Video[]>(`/videos?pipeline_id=${encodeURIComponent(id)}`)
			]);
			if (version !== request) return;
			pipeline = recipe;
			videos = rows.slice(-5).reverse();
			loadError = '';
			void fetchEstimate(recipeInput(recipe)).then(
				(estimate) => { if (version === request) scheduleEstimate = estimate; },
				() => { if (version === request) scheduleEstimate = null; }
			);
		} catch (caught) {
			if (version === request && (!silent || !pipeline)) loadError = caught instanceof Error ? caught.message : 'This recipe could not be loaded. Try again.';
		} finally {
			if (version === request) loading = false;
		}
	}
	async function run(count: number, isTest: boolean) {
		if (busy) return;
		busy = isTest ? 'test' : 'run';
		actionError = notice = '';
		try {
			await api.post<Video[]>(`/pipelines/${pipelineId}/run`, { count, is_test: isTest });
			void refreshShell();
			notice = isTest
				? `${count} test ${count === 1 ? 'video has' : 'videos have'} been started. Test videos never publish until you approve them.`
				: 'Your video has been started. Watch its progress under “Videos from this recipe”.';
			await load(true);
		} catch (caught) {
			actionError = caught instanceof Error ? caught.message : 'The video could not be started. Try again.';
		} finally {
			busy = '';
		}
	}
	async function toggleSchedule() {
		if (!pipeline || busy) return;
		busy = 'schedule';
		actionError = notice = '';
		try {
			const id = pipelineId;
			const updated = await api.put<Pipeline>(`/pipelines/${id}`, { ...recipeInput(pipeline), active: !pipeline.active });
			if (id !== pipelineId) return;
			request++;
			pipeline = { ...updated, assets: updated.assets ?? pipeline?.assets };
			notice = updated.active ? 'The schedule is running. New videos will start on their own at this pace.'
				: 'This recipe is paused. It will not start new videos on its own.';
		} catch (caught) {
			actionError = caught instanceof Error ? caught.message : 'That could not be done just now. Try again.';
		} finally {
			busy = '';
		}
	}
	async function deleteRecipe() {
		if (!pipeline || busy || deleteId !== pipelineId) return;
		busy = 'delete';
		actionError = '';
		try {
			await api.del(`/pipelines/${pipelineId}`);
			void refreshShell();
			await goto('/pipelines');
		} catch (caught) {
			actionError = caught instanceof Error ? caught.message : 'The recipe could not be deleted. Try again.';
			busy = '';
		}
	}
	afterNavigate(() => { if (pipelineId !== loadedId) void load(); });
	onMount(() => {
		void api.get<Settings>('/settings').then((settings) => (charactersBlocked = !charactersAllowed(settings))).catch(() => {});
		const timer = setInterval(() => { if (!loading && !busy) void load(true); }, 5000);
		return () => clearInterval(timer);
	});
</script>
<div class="container">
	{#if loading}<p class="muted">Loading…</p>{/if}
	{#if loadError}
		<Notice tone="error"><p>{loadError}</p><Button size="sm" href="/pipelines">Back to all recipes</Button></Notice>
	{/if}
	{#if pipeline}
		{@const recipe = pipeline}
		<PageHeader title={recipe.name} lede={recipe.niche} breadcrumb={{ href: '/pipelines', label: 'Recipes' }}>
			{#snippet actions()}
				<Badge tone={recipe.active ? 'ok' : 'neutral'}>{recipeState(recipe)}</Badge>
				<Button href={`/pipelines/${pipelineId}/edit`}>Change this recipe</Button>
				<Button id={recipe.active ? 'pause-recipe' : 'start-schedule'} disabled={!!busy} onclick={toggleSchedule}>
					{busy === 'schedule' ? (recipe.active ? 'Pausing…' : 'Starting…') : recipe.active ? 'Pause' : 'Start the schedule'}
				</Button>
			{/snippet}
		</PageHeader>
		{#if notice}<div class="message"><Notice tone="ok">{notice}</Notice></div>{/if}
		{#if actionError}<div class="message"><Notice tone="error">{actionError}</Notice></div>{/if}
		<div class="columns">
			<div class="main-column">
				<section class="card row-between" id="schedule">
					<div>
						<h2 class="label">Schedule</h2>
						<p class="pace">{recipePace(pipeline)}{pipeline.active ? ', on its own' : ' when the schedule is running'}</p>
						<p class="muted small">{pipeline.active
							? 'Pausing stops new videos starting on their own. Making a video by hand still works.'
							: 'This recipe is paused. Making a video by hand still works.'}</p>
					</div>
					{#if scheduleEstimate}
						<div class="price"><strong>about <Money usd={scheduleEstimate.per_month_usd} /></strong>
							<p class="small muted">a month at this pace, with practice mode off</p></div>
					{/if}
				</section>
				<CharactersAndSettings {pipelineId} assets={pipeline.assets ?? []} blocked={charactersBlocked} onChanged={() => load(true)} />
				<section>
					<div class="row-between video-heading">
						<h2>Videos from this recipe</h2>
						<a class="small" href="/videos">See all in Videos</a>
					</div>
					<div class="card video-list">
						{#if !videos.length}
							<p>No videos yet. Press “Make a video now” to start the first one.</p>
						{:else}
							<ul>
								{#each videos as video (video.id)}
									<li>
										<div class="row video-title">
											<a href="/videos/{video.id}">{video.title || 'A new video'}</a>
											{#if video.is_test}<Badge tone="needs">Test video</Badge>{/if}
											{#if video.practice}<Badge>Practice</Badge>{/if}
										</div>
										<StatusBadge status={video.status} youtubeId={video.youtube_id} />
										<span class="muted small">{timeAgo(video.created_at)}</span>
									</li>
								{/each}
							</ul>
						{/if}
					</div>
				</section>
			</div>
			<div class="stack">
				<section class="card stack">
					<h2 class="label">Make videos from this recipe</h2>
					<Button class="run" variant="primary" size="lg" id="make-video-now" disabled={!!busy} onclick={() => run(1, false)}>
						{busy === 'run' ? 'Starting…' : 'Make a video now'}
					</Button>
					<div id="make-test-batch">
						<Field label="Make a test batch" inputId="input-test-count"
							help="Starts one to three test videos from this recipe."
							hint="Test videos never publish until you approve them yourself, even if this recipe usually publishes on its own.">
							<div class="test-row">
								<select id="input-test-count" bind:value={testCount}>
									<option value={1}>1 test video</option><option value={2}>2 test videos</option><option value={3}>3 test videos</option>
								</select>
								<Button aria-label="Start test batch" disabled={!!busy} onclick={() => run(testCount, true)}>{busy === 'test' ? 'Starting…' : 'Start'}</Button>
							</div>
						</Field>
					</div>
				</section>
				<section class="card stack">
					<h2 class="label">The recipe at a glance</h2><KeyValueList items={recipeFacts(pipeline)} />
					{#if pipeline.look_setting_key || pipeline.look_cast_key}
						<div class="look-thumbs">
							{#if pipeline.look_setting_key}
								<figure>
									<Thumb src={`/api/media/${pipeline.look_setting_key}`} alt="Sample place for this recipe" ratio="9/16" width={72} />
									<figcaption>Places{#if isPracticeKey(pipeline.look_setting_key)} <Badge tone="needs">Practice picture</Badge>{/if}</figcaption>
								</figure>
							{/if}
							{#if pipeline.look_cast_key}
								<figure>
									<Thumb src={`/api/media/${pipeline.look_cast_key}`} alt="Six example characters for this recipe" ratio="9/16" width={72} />
									<figcaption>Characters{#if isPracticeKey(pipeline.look_cast_key)} <Badge tone="needs">Practice picture</Badge>{/if}</figcaption>
								</figure>
							{/if}
						</div>
					{/if}
				</section>
				<div>
					<Button id="delete-recipe" variant="link" class="delete" disabled={!!busy} onclick={() => (deleteId = pipelineId)}>
						{busy === 'delete' ? 'Deleting…' : 'Delete this recipe'}
					</Button>
					<p class="muted small">Videos already made, and the record of money spent on them, are kept.</p>
				</div>
			</div>
		</div>
	{/if}
</div>
<ConfirmDialog open={!!deleteId && deleteId === pipelineId} title="Delete recipe?" message={`Delete the recipe “${pipeline?.name ?? ''}”? Its videos and the money spent on them are kept.`}
	confirmLabel="Delete recipe" danger onclose={() => (deleteId = '')} onconfirm={() => void deleteRecipe()} />
<style>
	.columns { display: grid; grid-template-columns: minmax(0, 1fr) minmax(264px, 26.4%); gap: 28px; margin-top: 24px; }
	.main-column { display: grid; align-content: start; gap: var(--gap-section); }
	.message { margin-top: var(--gap-cards); }
	#schedule { align-items: center; padding: 18px 20px; overflow-wrap: anywhere; }
	.label { font: 600 var(--text-xs)/1.4 var(--font-text); color: var(--ink-muted); margin: 0; }
	.pace { font-weight: 600; margin: 5px 0; }
	.price strong { font: 600 calc(var(--text-stat) * .8)/1.15 var(--font-display); }
	.price { text-align: end; }
	.price p, #schedule p:last-child, .video-list p { margin: 0; }
	.video-heading { margin-bottom: 12px; align-items: center; }
	.video-heading h2 { font-size: var(--text-h3); margin: 0; }
	.video-list { padding-block: 0; }
	.video-list p { padding-block: 14px; }
	ul { margin: 0; padding: 0; list-style: none; }
	li { display: grid; grid-template-columns: 1fr auto 7rem; gap: 12px; align-items: center; padding-block: 12px; font-size: var(--text-sm); }
	li + li, #make-test-batch { border-top: 1px solid var(--line-soft); }
	li a { font-weight: 600; overflow-wrap: anywhere; text-decoration: none; }
	li a:hover { text-decoration: underline; }
	.video-title { gap: 4px 8px; min-width: 0; }
	li > span:last-child { text-align: end; }
	.columns :global(.run) { width: 100%; }
	.columns :global(.delete) { color: var(--bad-ink); padding-inline: 0; }
	#make-test-batch { padding-top: 12px; }
	#make-test-batch :global(.field) { margin: 0; }
	.look-thumbs { display: flex; flex-wrap: wrap; gap: 16px; }
	.look-thumbs figure { margin: 0; display: grid; justify-items: start; gap: 6px; }
	.look-thumbs figcaption { font-size: var(--text-xs); font-weight: 600; }
	.test-row { display: flex; flex-wrap: wrap; gap: 8px; }
	select { flex: 1 1 150px; min-width: 0; }
	@media (width <= 860px) { .columns { grid-template-columns: minmax(0, 1fr); gap: var(--gap-cards); } }
	@media (width < 540px) {
		li { grid-template-columns: auto 1fr; gap: 6px 10px; }
		.video-title { grid-column: 1 / -1; }
		.price { text-align: start; }
	}
</style>
