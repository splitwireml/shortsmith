<script lang="ts">
	import BarList from './ui/BarList.svelte';
	import Money from './ui/Money.svelte';
	import { timeAgo } from '$lib/format';
	import { stageLabel } from '$lib/status';
	import type { VideoDetail } from '$lib/types';

	import type { videoCostTotals } from '$lib/videoRows';
	let { video, costs }: { video: VideoDetail; costs: ReturnType<typeof videoCostTotals> } = $props();
</script>

<section class="card stack" id="video-cost">
	<div class="row-between">
		<h2>What this video cost</h2>
		<strong class="total"><Money usd={costs.total} /></strong>
	</div>
	<BarList items={costs.items} stacked emptyText="Nothing has been spent on this video yet." />
	{#if video.cost_events.length > 0}
		<!-- svelte-ignore a11y_no_noninteractive_tabindex (Scrollable table needs keyboard access.) -->
		<div class="table-scroll" tabindex="0" role="region" aria-label="Itemized video charges">
			<table class="data">
				<thead>
					<tr><th scope="col">Step</th><th scope="col">Why</th><th scope="col">When</th><th scope="col">Cost</th></tr>
				</thead>
				<tbody>
					{#each video.cost_events as event (event.id)}
						<tr>
							<td>{stageLabel(event.stage)}</td>
							<td>{event.reason || '—'}</td>
							<td>{timeAgo(event.created_at)}</td>
							<td><Money usd={event.cost_usd} /></td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
	<p class="muted small">
		{#if video.status !== 'published'}Finished clips are kept, so retrying a stopped video never pays for them twice. {/if}
		<a href="/costs">See all money spent</a>
	</p>
</section>

<style>
	h2, p { margin-bottom: 0; }
	.total { font: 600 var(--text-panel)/1.2 var(--font-display); white-space: nowrap; }
</style>
