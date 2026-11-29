<script lang="ts">
	import { timeAgo } from '$lib/format';
	import { recipeApproval, recipePace, recipeState } from '$lib/recipeSteps';
	import type { Pipeline } from '$lib/types';
	import Badge from './ui/Badge.svelte';
	import Button from './ui/Button.svelte';

	let { recipe, busy, running, changing, onRun, onToggle }: {
		recipe: Pipeline; busy: boolean; running: boolean; changing: boolean;
		onRun: () => void; onToggle: () => void;
	} = $props();

	const href = $derived(`/pipelines/${recipe.id}`);
	const runLabel = $derived(running ? 'Starting…' : 'Make a video now');
	const scheduleLabel = $derived(changing ? (recipe.active ? 'Pausing…' : 'Starting…') : recipe.active ? 'Pause' : 'Start the schedule');
	const facts = $derived([
		{ label: 'Schedule', value: recipePace(recipe) },
		{ label: 'Length', value: `About ${recipe.target_seconds} seconds · ${recipe.video_resolution}` },
		{ label: 'Approval', value: recipeApproval(recipe) },
		{ label: 'Last scheduled start', value: recipe.last_run_at ? timeAgo(recipe.last_run_at) : 'Not yet' }
	]);
</script>

<article class="card">
	<div><Badge tone={recipe.active ? 'ok' : 'neutral'}>{recipeState(recipe)}</Badge></div>
	<h2><a href={href}>{recipe.name}</a></h2>
	<p>{recipe.niche}</p>
	<dl>
		{#each facts as fact (fact.label)}
			<div><dt>{fact.label}</dt><dd>{fact.value}</dd></div>
		{/each}
	</dl>
	<div class="row actions">
		<Button variant="primary" aria-label={`${runLabel} (${recipe.name})`} disabled={busy} onclick={onRun}>{runLabel}</Button>
		<Button {href} aria-label={`Open ${recipe.name}`}>Open</Button>
		<Button variant="link" class="schedule-action" aria-label={`${scheduleLabel} (${recipe.name})`} disabled={busy} onclick={onToggle}>
			{scheduleLabel}
		</Button>
	</div>
</article>

<style>
	article { display: flex; flex-direction: column; padding: 20px; overflow-wrap: anywhere; }
	h2 { margin: 8px 0 6px; }
	h2 a { text-decoration: none; }
	h2 a:hover { text-decoration: underline; }
	p { color: var(--ink-2); margin: 0 0 16px; }
	dl { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 16px;
		border-block: 1px solid var(--line-soft); padding: 12px 0; margin: 0 0 16px; }
	dt { color: var(--ink-muted); font-size: var(--text-xs); }
	dd { margin: 0; font-size: var(--text-sm); font-weight: 500; }
	.actions { margin-top: auto; gap: 8px; }
	.actions :global(.schedule-action) { margin-left: auto; }
</style>
