<script lang="ts">
	import { byRecipe, formatCostPerView, insightsPath, recentSeries, totals } from '$lib/analytics';
	import { api } from '$lib/api';
	import Button from '$lib/components/ui/Button.svelte';
	import LineChart from '$lib/components/ui/LineChart.svelte';
	import Meter from '$lib/components/ui/Meter.svelte';
	import Money from '$lib/components/ui/Money.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import StatTile from '$lib/components/ui/StatTile.svelte';
	import { timeAgo } from '$lib/format';
	import type { InsightVideo, InsightsResponse, Pipeline } from '$lib/types';
	import { onMount } from 'svelte';

	let pipelines = $state.raw<Pipeline[]>([]);
	let recipeLoad = $state<'loading' | 'ready' | 'error'>('loading');
	let rows = $state.raw<InsightVideo[]>([]);
	let recipe = $state('');
	let loaded = $state(false);
	let loading = $state(true);
	let error = $state('');
	let request = 0;

	const figures = $derived(totals(rows));
	const groups = $derived(byRecipe(rows, pipelines));
	const names = $derived(new Map(pipelines.map(({ id, name }) => [id, name])));
	const chart = $derived(recentSeries(rows));
	const number = new Intl.NumberFormat();
	const count = (value: number | null | undefined, empty = 'Not known yet') => value == null ? empty : number.format(value);
	const percent = (value: number | null, empty = 'Not known yet') => value === null ? empty : `${Math.round(value)}%`;

	async function loadRecipes() {
		recipeLoad = 'loading';
		try {
			pipelines = await api.get<Pipeline[]>('/pipelines');
			recipeLoad = 'ready';
		} catch { recipeLoad = 'error'; }
	}

	async function load() {
		const latest = ++request;
		loading = true;
		error = '';
		try {
			const data = await api.get<InsightsResponse>(insightsPath(recipe));
			if (latest === request) { rows = data.videos ?? []; loaded = true; }
		} catch (caught) {
			if (latest !== request) return;
			loaded = false;
			error = caught instanceof Error ? caught.message : 'Viewer numbers could not be loaded. Try again.';
		} finally {
			if (latest === request) loading = false;
		}
	}

	onMount(() => {
		void load();
		void loadRecipes();
	});
</script>

<div class="container analytics">
	<PageHeader title="Analytics" lede="How your published videos are doing on YouTube.">
		{#snippet actions()}
			<div class="row small muted filter"><label for="analytics-recipe">Recipe</label>
				<select id="analytics-recipe" value={recipe} onchange={(event) => { recipe = event.currentTarget.value; loaded = false; void load(); }}>
					<option value="">All recipes</option>
					{#each pipelines as pipeline (pipeline.id)}<option value={String(pipeline.id)}>{pipeline.name}</option>{/each}
				</select>
			</div>
		{/snippet}
	</PageHeader>
	{#if recipeLoad === 'error'}<Notice tone="error"><p>Recipes could not be loaded.</p><Button size="sm" onclick={loadRecipes}>Try again</Button></Notice>{/if}
	{#if loading}<p class="muted">Loading…</p>{/if}
	{#if error}<Notice tone="error"><p>{error}</p><Button size="sm" onclick={load}>Try again</Button></Notice>{/if}
	{#if loaded}
		<div class="figures">
			<StatTile label="Views" value={count(figures.views)} note={`across ${rows.length} published ${rows.length === 1 ? 'video' : 'videos'}`} />
			<StatTile label="How much watched" value={percent(figures.watched)} note="of each video, on average" />
			<StatTile label="New subscribers" value={count(figures.subscribers)} note="gained from these videos" />
			<StatTile label="Cost per view" value={formatCostPerView(figures.costPerView)} note="money spent for each view" />
		</div>
		<div class="overview">
			<section class="card arrival">
				<h2>How quickly views arrive</h2>
				<p class="muted small">Views counted at each check after publishing · 3 most recent videos with numbers</p>
				{#if chart.series.length}
					<div class="plot">
						<LineChart {...chart} summary={`Views after publishing: ${chart.series.map(({ label, points }) =>
							`${label}, ${points.map(({ x, y }) => `${count(y)} at ${x}`).join(', ')}`).join('; ')}.`} />
					</div>
					<p class="muted small axis">Time since publishing</p>
					<div class="sr-only"><table>
						<caption>Views at each check after publishing</caption>
						<thead><tr><th scope="col">Video</th>{#each chart.xLabels as label (label)}<th scope="col">{label}</th>{/each}</tr></thead>
						<tbody>{#each chart.series as line (line.label)}<tr><th scope="row">{line.label}</th>
							{#each chart.xLabels as label (label)}<td>{count(line.points.find((point) => point.x === label)?.y, '—')}</td>{/each}</tr>{/each}</tbody>
					</table></div>
				{:else}<p class="muted">No viewer checks to show yet.</p>{/if}
			</section>
			<section class="card by-recipe">
				<h2>By recipe</h2>
				{#if recipeLoad === 'loading'}<p class="muted">Loading recipes…</p>
				{:else if recipeLoad === 'ready' && !groups.length}<p class="muted">No published videos to group yet.</p>{/if}
				{#each groups as group (group.pipeline_id)}
					<div class="recipe">
						<div class="row-between"><a href="/pipelines/{group.pipeline_id}"><strong>{group.name}</strong></a><span class="muted small">{group.published} published</span></div>
						<div class="row-between small"><span class="muted">Views</span><strong>{count(group.views, '—')}</strong></div>
						{#if group.views !== null}<Meter label={`Views for ${group.name}`} value={group.views} max={groups[0].views ?? 0} size="sm" />{/if}
						<div class="row-between small"><span class="muted">How much watched</span>
							<strong>{group.watched === null ? 'Not known yet' : `${percent(group.watched)} on average`}</strong></div>
					</div>
				{/each}
				<a class="lessons-link small" href="/insights">See what Shortsmith learned from these</a>
			</section>
		</div>
	{/if}
	<section class="card" id="performance">
		<h2>How published videos did</h2>
		{#if loaded && rows.length}
			<!-- svelte-ignore a11y_no_noninteractive_tabindex (Scrollable table needs keyboard access.) -->
			<div class="table-scroll" tabindex="0" role="region" aria-label="Published video performance">
				<table class="data">
					<thead><tr><th scope="col">Video</th><th scope="col">Published</th><th scope="col">Views</th>
						<th scope="col">Likes</th><th scope="col">Comments</th><th scope="col">Shares</th>
						<th scope="col">New subscribers</th><th scope="col">How much watched</th><th scope="col">Cost</th></tr></thead>
					<tbody>
						{#each rows as row (row.id)}
							{@const checked = row.snapshots?.length !== 0}
							{@const name = row.pipeline_id === undefined ? undefined : names.get(row.pipeline_id)}
							<tr>
								<td><a href="/videos/{row.id}"><strong>{row.title || `Video ${row.id}`}</strong></a>
									{#if name}<div class="muted small">{name}</div>{/if}</td>
								<td class="muted">{row.published_at ? timeAgo(row.published_at) : '—'}</td>
								<td>{checked ? count(row.views) : '—'}</td><td>{checked ? count(row.likes) : '—'}</td>
								<td>{checked ? count(row.comments) : '—'}</td><td>{count(row.shares, '—')}</td>
								<td>{count(row.subscribers_gained, '—')}</td>
								<td>{#if checked && row.avg_view_percent !== null}
									<div class="watched"><Meter value={row.avg_view_percent} max={100} size="sm" label="Percentage watched" />{percent(row.avg_view_percent)}</div>
								{:else}—{/if}</td>
								<td><Money usd={row.cost_usd} /></td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{:else if loaded}
			<p class="empty muted">No published videos to measure yet. Numbers are collected after 1 hour, 6 hours, a day, two days, three days, a week and four weeks.</p>
		{/if}
	</section>
	{#if loaded && rows.length}
		<p class="muted small footnote">Open a video to see its numbers check by check and what Shortsmith learned from it. Numbers are collected 1 hour, 6 hours, 1 day, 2 days, 3 days, 1 week and 4 weeks after publishing. “How much watched” takes two to three days to appear, because YouTube works it out slowly.</p>
	{/if}
</div>

<style>
	.analytics { display: grid; grid-template-columns: minmax(0, 1fr); gap: 20px; }
	.filter { flex-wrap: nowrap; }
	select { width: auto; max-width: 220px; }
	.figures { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
	.overview { display: flex; flex-wrap: wrap; gap: var(--gap-cards); }
	.overview .card { padding: 20px; }
	.arrival { flex: 999 1 520px; }
	.by-recipe { flex: 1 1 320px; display: flex; flex-direction: column; gap: 14px; }
	.recipe { display: grid; gap: 7px; padding-bottom: 14px; border-bottom: 1px solid var(--line-soft); }
	.recipe:last-of-type { border: 0; }
	.recipe .row-between { align-items: baseline; }
	.lessons-link { margin-top: auto; color: var(--ink); font-weight: 600; }
	.axis { text-align: center; margin: 0; }
	#performance { padding: 0; overflow: hidden; }
	#performance h2 { padding: 18px 20px 6px; margin: 0; }
	#performance .table-scroll { border: 0; border-radius: 0; }
	table.data { min-width: 840px; }
	td:first-child { min-width: 200px; }
	td:nth-child(n+3):not(:nth-child(8)), th:nth-child(n+3):not(:nth-child(8)) { text-align: right; }
	.watched { display: grid; grid-template-columns: 1fr 3ch; align-items: center; gap: 8px; min-width: 92px; }
	.empty { padding: 8px 20px 0; }
	.footnote { margin-bottom: 0; }
	@media (width < 860px) {
		.figures { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		.plot :global(svg text) { font-size: var(--text-base); }
	}
</style>
