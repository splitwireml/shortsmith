<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$lib/api';
	import StatusBadge from '$lib/components/StatusBadge.svelte';
	import Badge from '$lib/components/ui/Badge.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import Money from '$lib/components/ui/Money.svelte';
	import Meter from '$lib/components/ui/Meter.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import PillGroup from '$lib/components/ui/PillGroup.svelte';
	import Thumb from '$lib/components/ui/Thumb.svelte';
	import { timeAgo } from '$lib/format';
	import { sortVideos, type SortOrder } from '$lib/sort';
	import { countByGroup, filterRows, videoRows, videoThumbnail, type VideoGroup } from '$lib/videoRows';
	import type { CostsSummary, InsightsResponse, InsightVideo, Pipeline, Video } from '$lib/types';

	const groups: { id: VideoGroup | 'all'; label: string }[] = [
		{ id: 'all', label: 'All' }, { id: 'needs-you', label: 'Needs you' },
		{ id: 'being-made', label: 'Being made' }, { id: 'published', label: 'Published' },
		{ id: 'stopped', label: 'Stopped' }, { id: 'rejected', label: 'Rejected' },
		{ id: 'archived', label: 'Archived' }
	];

	let videos = $state.raw<Video[]>([]);
	let pipelines = $state.raw<Pipeline[]>([]);
	let costs = $state.raw<CostsSummary['by_video']>([]);
	let insights = $state.raw<InsightVideo[]>([]);
	let group = $state<VideoGroup | 'all'>('all');
	let recipeId = $state<number | null>(null);
	let search = $state('');
	let sortOrder = $state<SortOrder>('newest');
	let loading = $state(true);
	let error = $state('');
	let actionError = $state('');
	let retrying = $state<number | null>(null);
	let loadVersion = 0;
	let numbersVersion = 0;
	let header: HTMLDivElement;

	const counts = $derived(countByGroup(videos));
	const pills = $derived(groups.filter(({ id }) => id !== 'archived' || counts.archived)
		.map((item) => ({ ...item, count: counts[item.id] })));
	const activeGroup = $derived(group === 'archived' && !counts.archived ? 'all' : group);
	const rows = $derived(filterRows(videoRows(sortVideos(videos, sortOrder), pipelines, costs, insights),
		{ group: activeGroup, recipeId, search }));

	async function loadVideos(silent = false) {
		const version = ++loadVersion;
		if (!silent) loading = true;
		try {
			const next = await api.get<Video[]>('/videos');
			if (version !== loadVersion) return;
			setVideos(next, loading);
			error = '';
		} catch (caught) {
			if (version === loadVersion && (!silent || !videos.length)) {
				error = caught instanceof Error ? caught.message : 'Videos could not be loaded. Try again.';
			}
		} finally {
			if (version === loadVersion) loading = false;
		}
	}

	function loadNumbers() {
		const version = ++numbersVersion;
		void api.get<CostsSummary>('/costs/summary?start=2000-01-01').then((summary) => {
			if (version === numbersVersion) costs = summary.by_video;
		}).catch(() => {});
		void api.get<InsightsResponse>('/insights').then((response) => {
			if (version === numbersVersion) insights = response.videos;
		}).catch(() => {});
	}

	function setVideos(next: Video[], initial = false) {
		// /videos returns rows in ID order.
		const statusChanged = next.length !== videos.length ||
			next.some((video, i) => videos[i]?.id !== video.id || videos[i]?.status !== video.status);
		videos = next;
		if (initial || statusChanged) loadNumbers();
	}

	async function retry(id: number) {
		if (retrying !== null) return;
		const focusedRow = document.activeElement?.closest('#videos-list tr');
		retrying = id;
		actionError = '';
		try {
			const updated = await api.post<Video>(`/videos/${id}/retry`);
			if (focusedRow && (document.activeElement === document.body || focusedRow.contains(document.activeElement))) {
				const heading = header?.querySelector('h1');
				if (heading) { heading.tabIndex = -1; heading.focus(); }
			}
			setVideos(videos.map((video) => video.id === id ? updated : video));
			await loadVideos(true);
		} catch (caught) {
			actionError = caught instanceof Error ? caught.message : 'That could not be done just now. Try again.';
		} finally {
			retrying = null;
		}
	}

	onMount(() => {
		void api.get<Pipeline[]>('/pipelines').then((items) => (pipelines = items)).catch(() => {});
		void loadVideos();
		const timer = setInterval(() => void loadVideos(true), 5000);
		return () => clearInterval(timer);
	});
</script>

<div class="container catalog">
	<div bind:this={header}><PageHeader title="Videos" lede="Every video, at whatever step it has reached." /></div>
	<div class="toolbar">
		<PillGroup items={pills} selected={activeGroup} id="filter-stage" label="Show one status"
			onselect={(id) => (group = id as VideoGroup | 'all')} />
		<div class="filters">
			<label class="search">
				<Icon name="search" size={16} />
				<input type="search" aria-label="Search videos" placeholder="Search videos" bind:value={search} />
			</label>
			<label for="filter-recipe">Recipe
				<select id="filter-recipe" bind:value={recipeId}>
					<option value={null}>All recipes</option>
					{#each pipelines as pipeline (pipeline.id)}
						<option value={pipeline.id}>{pipeline.name}</option>
					{/each}
				</select>
			</label>
			<label for="sort-by">Sort
				<select id="sort-by" bind:value={sortOrder}>
					<option value="newest">Newest first</option>
					<option value="oldest">Oldest first</option>
					<option value="name-az">Name A–Z</option>
					<option value="name-za">Name Z–A</option>
				</select>
			</label>
		</div>
	</div>

	{#if loading}<p class="muted">Loading…</p>{/if}
	{#if error}
		<Notice tone="error">
			<p>{error}</p>
			<Button size="sm" onclick={() => void loadVideos()}>Try again</Button>
		</Notice>
	{/if}
	{#if actionError}<Notice tone="error">{actionError}</Notice>{/if}

	<!-- svelte-ignore a11y_no_noninteractive_tabindex (Scrollable table needs keyboard access.) -->
	<div id="videos-list" class:table-scroll={rows.length > 0}
		role={rows.length ? 'region' : undefined} aria-label={rows.length ? 'Videos list' : undefined}
		tabindex={rows.length ? 0 : undefined}>
		{#if rows.length}
			<table class="data">
				<thead>
					<tr>
						<th scope="col">Video</th><th scope="col">Status</th><th scope="col">Quality</th>
						<th scope="col">Cost</th><th scope="col">Views</th><th scope="col">Watched</th>
						<th scope="col">Started</th><th scope="col"><span class="sr-only">Action</span></th>
					</tr>
				</thead>
				<tbody>
					{#each rows as { video, group: rowGroup, recipe, cost, views, watched, note } (video.id)}
						<tr>
							<td>
								<div class="identity">
									<Thumb src={videoThumbnail(video)}
										alt="" ratio="9/16" width={36} />
									<div>
										<a class="title" href="/videos/{video.id}">{video.title || 'A new video'}</a>
										{#if video.is_test}<Badge tone="needs">Test video</Badge>{/if}
										{#if video.practice}<Badge>Practice</Badge>{/if}
										<p class="muted small">{[recipe, note].filter(Boolean).join(' · ') || '—'}</p>
									</div>
								</div>
							</td>
							<td><StatusBadge status={video.status} youtubeId={video.youtube_id} /></td>
							<td>{typeof video.review?.score === 'number' ? `${video.review.score} / 10` : '—'}</td>
							<td>{#if cost === null}—{:else}<Money usd={cost} />{/if}</td>
							<td>{views?.toLocaleString() ?? '—'}</td>
							<td>
								{#if watched === null}—
								{:else}
									<div class="watched">
										<Meter value={watched} max={100} size="sm" label="Average percent watched" />
										{Math.round(watched)}%
									</div>
								{/if}
							</td>
							<td>{timeAgo(video.created_at)}</td>
							<td>
								{#if rowGroup === 'needs-you'}
									<Button href="/videos/{video.id}?tab=decide" size="xs" variant="primary">Watch and decide</Button>
								{:else if rowGroup === 'stopped'}
									<Button size="xs" disabled={retrying !== null} onclick={() => void retry(video.id)}>
										{retrying === video.id ? 'Starting again…' : 'Retry'}
									</Button>
								{:else}
									<Button href="/videos/{video.id}" size="xs" variant="link">Open</Button>
								{/if}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{:else if !loading && !error}
			<section class="card">
				<h2>Nothing to show</h2>
				<p>No videos match. Make one from a <a href="/pipelines">recipe</a>, or widen the choices above.</p>
			</section>
		{/if}
	</div>
</div>

<style>
	.catalog { display: grid; gap: 20px; min-width: 0; }
	.toolbar, .filters { display: flex; align-items: center; flex-wrap: wrap; gap: 12px 20px; }
	.toolbar { justify-content: space-between; }
	.filters { gap: 8px; }
	label { display: inline-flex; align-items: center; gap: 6px; font-size: var(--text-xs); color: var(--ink-muted); min-width: 0; }
	select, input { min-height: var(--h-sm); font-size: var(--text-sm); max-width: 180px; }
	.search { position: relative; }
	.search :global(svg) { position: absolute; left: 10px; pointer-events: none; }
	input { padding-left: 34px; }
	#videos-list { position: relative; }
	table { min-width: 900px; font-variant-numeric: tabular-nums; }
	td:not(:first-child) { white-space: nowrap; }
	td:last-child { text-align: right; }
	.identity { display: flex; align-items: center; gap: 12px; min-width: 160px; }
	.title { font-weight: 600; line-height: 1.25; text-decoration: none; overflow-wrap: anywhere; }
	.title:hover { text-decoration: underline; }
	.identity p, .catalog > p { margin-bottom: 0; }
	.watched { display: grid; gap: 4px; grid-template-columns: minmax(24px, 1fr) auto; align-items: center; }
	@media (pointer: coarse) { select, input { min-height: var(--h-lg); } }
</style>
