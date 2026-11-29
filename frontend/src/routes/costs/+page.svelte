<script lang="ts">
	import { spendingDate, spendingRows } from '$lib/costs';
	import { api } from '$lib/api';
	import CostsByDay from '$lib/components/CostsByDay.svelte';
	import MonthSpend from '$lib/components/MonthSpend.svelte';
	import BarList from '$lib/components/ui/BarList.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Meter from '$lib/components/ui/Meter.svelte';
	import Money from '$lib/components/ui/Money.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import { practiceState, readPracticeSettings } from '$lib/practice.svelte';
	import type { CostsSummary, Video } from '$lib/types';
	import { onMount } from 'svelte';

	let summary = $state.raw<CostsSummary | null>(null);
	let videos = $state.raw<Video[]>([]);
	let cap = $state<number | null>(null);
	let loading = $state(true);
	let error = $state('');
	const rows = $derived(summary ? spendingRows(summary, videos) : null);

	async function load() {
		loading = true;
		error = '';
		try {
			const [cost, list, settings] = await Promise.all([
				api.get<CostsSummary>('/costs/summary'), api.get<Video[]>('/videos').catch(() => []),
				readPracticeSettings().catch(() => null)
			]);
			summary = cost;
			videos = list;
			cap = settings?.per_video_cap_usd ?? null;
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'Spending could not be loaded. Try again.';
		} finally { loading = false; }
	}

	onMount(load);
</script>

<div class="container spending">
	<PageHeader title="Money spent" lede="Every paid step is written down. This is the whole story of the money.">
		{#snippet actions()}<Button href="/settings?tab=money">Change your budget</Button>{/snippet}
	</PageHeader>
	{#if loading}<p class="muted">Loading…</p>{/if}
	{#if error}<Notice tone="error"><p>{error}</p><Button size="sm" onclick={load}>Try again</Button></Notice>{/if}

	{#if summary && rows}
		<div class="top">
			<div id="costs-month"><MonthSpend {summary} {cap} detail /></div>
			<CostsByDay spending={summary.by_day} />
		</div>
		<div class="grid-2 breakdown">
			<section class="card" id="costs-by-stage">
				<h2>Where the money goes, by step</h2>
				{#if practiceState.on}
					<div class="practice"><Notice tone="warn">Practice mode is on: making clips, the start and end pictures, the thumbnail picture,
						pictures and voices for characters and settings, and voice-overs are free, so those
						steps show $0.00. Writing the plan and checking quality can still cost a few cents.</Notice></div>
				{/if}
				<BarList items={rows.stages} stacked emptyText="Nothing has been spent yet." />
				{#if rows.stages[0]?.id === 'video' && rows.stages[0].usd > (summary.total_usd * 0.8)}
					<p class="muted small footnote">Making the moving clips is nearly all of the cost, charged for every second of video.</p>
				{/if}
			</section>
			<section class="card" id="costs-by-recipe">
				<h2>By recipe</h2>
				<BarList items={rows.recipes} stacked emptyText="Nothing has been spent yet." />
				<p class="muted small footnote">“No particular recipe” covers things like help answers, which belong to no recipe.</p>
			</section>
		</div>
		<section class="card video-costs">
			<div class="row-between table-heading"><h2>Cost per video</h2><p class="muted small">Open a video to see every line that made up its total.</p></div>
			{#if rows.videos.length}
				<!-- svelte-ignore a11y_no_noninteractive_tabindex (Scrollable table needs keyboard access.) -->
				<div class="table-scroll" tabindex="0" role="region" aria-label="Spending per video">
					<table class="data">
						<thead><tr><th scope="col">Video</th><th scope="col">Recipe</th><th scope="col">Started</th><th scope="col" class="cost">Cost</th></tr></thead>
						<tbody>
							{#each rows.videos as row (row.video_id)}
								<tr>
									<td><a href="/videos/{row.video_id}">{row.title}</a>{#if row.isTest}<span class="muted small"> · Test video</span>{/if}</td>
									<td class="muted">{row.recipe ?? '—'}</td>
									<td class="muted">{spendingDate(row.started)}</td>
									<td><div class="cost-cell"><Meter value={row.usd} max={rows.videos[0].usd} size="sm" label={`Relative cost of ${row.title}`} />
										<strong><Money usd={row.usd} /></strong></div></td>
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
			{:else}<p class="muted empty">No video has cost anything yet.</p>{/if}
		</section>
	{/if}
</div>

<style>
	.spending { display: grid; gap: 20px; }
	.top { display: flex; flex-wrap: wrap; gap: var(--gap-cards); }
	#costs-month { flex: 1 1 340px; min-width: 0; display: grid; }
	.breakdown { align-items: start; }
	.breakdown .card { padding: 20px; }
	h2 { margin-block: 0 12px; }
	.practice { margin-bottom: 12px; font-size: var(--text-xs); }
	.footnote { margin: 12px 0 0; }
	.video-costs { padding: 0; overflow: hidden; }
	.video-costs .table-scroll { border: 0; border-radius: 0; }
	.table-heading { align-items: baseline; padding: 18px 20px 6px; }
	.table-heading > * { margin: 0; }
	.empty { padding-inline: 20px; }
	.cost { text-align: right; }
	.cost-cell { display: grid; grid-template-columns: minmax(60px, 140px) auto; gap: 12px; align-items: center; justify-content: end; white-space: nowrap; }
	table { min-width: 600px; }
	@media (width <= 860px) { .top { display: grid; grid-template-columns: minmax(0, 1fr); } }
</style>
