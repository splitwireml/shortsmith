<script lang="ts">
	import { api } from '$lib/api';
	import { assetState, inputFromAsset } from '$lib/assets';
	import { practiceState } from '$lib/practice.svelte';
	import type { Asset } from '$lib/types';
	import Badge from './ui/Badge.svelte';
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';
	import Switch from './ui/Switch.svelte';
	import Thumb from './ui/Thumb.svelte';

	let { pipelineId, assets, blocked, onChanged }: {
		pipelineId: string; assets: Asset[]; blocked: boolean; onChanged: () => void | Promise<void>;
	} = $props();

	let busyId = $state<number | null>(null);
	let error = $state('');

	async function setUsed(asset: Asset, active: boolean) {
		if (busyId !== null) return;
		busyId = asset.id;
		error = '';
		try {
			await api.put<Asset>(`/assets/${asset.id}`, { ...inputFromAsset(asset), active });
			await onChanged();
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'That could not be done just now. Try again.';
		} finally {
			busyId = null;
		}
	}
</script>

<section id="characters-and-settings">
	<h2>Characters and settings</h2>
	{#if blocked}
		<Notice tone="warn">
			<p>Characters and settings only work with Google for now.</p>
			<a href="/settings?highlight=media-choices">Switch clips, pictures and voices back to Google in Advanced settings</a>
		</Notice>
	{:else}
		<p class="muted small">Optional. Videos can show these characters and places, and a character can narrate in their own voice.</p>
		<div class="row add">
			<Button size="sm" icon="plus" href="/pipelines/{pipelineId}/assets/new?kind=character">Add a character</Button>
			<Button size="sm" icon="plus" href="/pipelines/{pipelineId}/assets/new?kind=environment">Add a setting</Button>
		</div>
	{/if}

	{#if error}<Notice tone="error">{error}</Notice>{/if}

	{#if assets.length}
		<div class="cast-list">
			{#each assets as asset (asset.id)}
				{@const state = assetState(asset, practiceState.on)}
				<article class="card cast-card" class:greyed={blocked}>
					<Thumb src={asset.appearance_key && `/api/media/${asset.appearance_key}`}
						alt={asset.appearance_key ? `Picture of ${asset.name}` : 'No picture yet'} ratio="3/4" width={72} />
					<div class="cast-body">
						<div class="row-between">
							<h3>{#if blocked}{asset.name}{:else}<a href="/pipelines/{pipelineId}/assets/{asset.id}">{asset.name}</a>{/if}</h3>
							<Badge tone={blocked ? 'neutral' : state === 'ready' ? 'ok' : state === 'practice-only' ? 'needs' : 'neutral'} mark="none">
								{blocked ? 'Not used for now' : state === 'ready' ? 'Ready' : state === 'practice-only' ? 'Practice picture' : 'Not ready'}
							</Badge>
						</div>
						<p class="muted small">{asset.kind === 'character' ? 'Character' : 'Setting'}{#if asset.kind === 'character' && asset.role} · {asset.role}{/if}</p>
						{#if !blocked && state === 'practice-only'}
							<p class="muted small">Make it again with practice mode off to use it in real videos.</p>
						{:else if !blocked && state === 'not-ready'}
							<p class="muted small">{asset.kind === 'environment' ? 'Make the look first.' : 'Make the appearance first.'}</p>
						{/if}
						<div class="row used">
							<Switch id="used-in-videos-{asset.id}" size="sm" label="Used in new videos"
								checked={asset.active} disabled={blocked || (busyId !== null && busyId !== asset.id)}
								busy={busyId === asset.id} onchange={(active) => void setUsed(asset, active)} />
							<label for="used-in-videos-{asset.id}">Used in new videos</label>
							{#if busyId === asset.id}<span class="muted small">Saving…</span>{/if}
						</div>
					</div>
				</article>
			{/each}
		</div>
	{:else if !blocked}
		<p class="muted small">None yet. Add a character or a place your videos can come back to.</p>
	{/if}
</section>

<style>
	h2 { font-size: var(--text-h3); margin-bottom: 4px; }
	h3 { font: 600 var(--text-base)/1.3 var(--font-text); margin: 0; }
	h3 a { text-decoration: none; }
	h3 a:hover { text-decoration: underline; }
	p { margin: 4px 0 0; }
	.add { gap: 8px; margin: 10px 0; }
	.cast-list { display: grid; gap: 12px; margin-top: 12px; grid-template-columns: repeat(auto-fit, minmax(min(300px, 100%), 1fr)); }
	.cast-card { display: flex; align-items: flex-start; gap: 12px; padding: 12px; }
	.cast-body { display: flex; flex-direction: column; align-self: stretch; flex: 1; min-width: 0; overflow-wrap: anywhere; }
	.used { margin-top: auto; padding-top: 10px; gap: 6px; font-size: var(--text-xs); }
	.greyed { background: var(--bg); color: var(--ink-muted); }
	.greyed :global(img) { filter: grayscale(1); }
</style>
