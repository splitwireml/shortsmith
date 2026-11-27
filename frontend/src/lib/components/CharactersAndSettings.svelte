<script lang="ts">
	// The recipe's characters and settings, one small card each.
	// Switching “Used in new videos” saves straight away. While any media
	// comes from a company other than Google they are blocked: the cards
	// stay, greyed, and nothing can be added or switched.
	import { api } from '$lib/api';
	import { assetState, inputFromAsset, type AssetState } from '$lib/assets';
	import { practiceState } from '$lib/practice.svelte';
	import type { Asset } from '$lib/types';

	type Props = {
		pipelineId: string;
		assets: Asset[];
		blocked: boolean;
		onChanged: () => void | Promise<void>;
	};

	let { pipelineId, assets, blocked, onChanged }: Props = $props();

	let busyId = $state<number | null>(null);
	let error = $state('');
	let failedPictures = $state<Set<number>>(new Set());

	function badge(readiness: AssetState): { text: string; tone: string } {
		if (readiness === 'ready') return { text: 'Ready', tone: 'badge-ok' };
		if (readiness === 'practice-only') return { text: 'Practice picture', tone: 'badge-needs' };
		return { text: 'Not ready', tone: '' };
	}

	function stateNote(asset: Asset, readiness: AssetState): string {
		if (readiness === 'practice-only') {
			return 'Make it again with practice mode off to use it in real videos.';
		}
		if (readiness === 'not-ready') {
			return asset.kind === 'environment'
				? 'Make the look first.'
				: 'Make the appearance first.';
		}
		return '';
	}

	async function setUsed(asset: Asset, input: HTMLInputElement) {
		if (busyId !== null) return;
		busyId = asset.id;
		error = '';
		try {
			await api.put<Asset>(`/assets/${asset.id}`, {
				...inputFromAsset(asset),
				active: input.checked
			});
			await onChanged();
		} catch (caught) {
			// The box must not claim a change that was never saved.
			input.checked = asset.active;
			error =
				caught instanceof Error ? caught.message : 'That could not be done just now. Try again.';
		} finally {
			busyId = null;
		}
	}

	function pictureFailed(id: number) {
		failedPictures = new Set(failedPictures).add(id);
	}
</script>

<section class="card stack" id="characters-and-settings">
	<div>
		<h2>Characters and settings</h2>
		{#if blocked}
			<div class="google-only">
				<p>Characters and settings only work with Google for now.</p>
				<p>
					<a href="/settings?highlight=media-choices">
						Switch clips, pictures and voices back to Google in Advanced settings
					</a>
				</p>
			</div>
		{:else}
			<p class="muted">
				Optional. Videos can show these characters and places, and a character can narrate in
				their own voice.
			</p>
		{/if}
	</div>

	{#if error}
		<div class="error-box"><p>{error}</p></div>
	{/if}

	{#if assets.length > 0}
		<div class="cast-list">
			{#each assets as asset (asset.id)}
				{@const readiness = assetState(asset, practiceState.on)}
				{@const stateBadge = blocked ? { text: 'Not used for now', tone: '' } : badge(readiness)}
				{@const note = blocked ? '' : stateNote(asset, readiness)}
				<article class={['cast-card', blocked && 'greyed']}>
					{#if asset.appearance_key && !failedPictures.has(asset.id)}
						<img
							class="cast-picture"
							src="/api/media/{asset.appearance_key}"
							alt="Picture of {asset.name}"
							onerror={() => pictureFailed(asset.id)}
						/>
					{:else}
						<div class="no-picture">No picture yet</div>
					{/if}
					<div class="cast-body">
						<div class="row-between">
							<h3>
								{#if blocked}
									{asset.name}
								{:else}
									<a href="/pipelines/{pipelineId}/assets/{asset.id}">{asset.name}</a>
								{/if}
							</h3>
							<span class="badge {stateBadge.tone}">{stateBadge.text}</span>
						</div>
						<p class="muted small">
							{asset.kind === 'character' ? 'Character' : 'Setting'}{#if asset.kind ===
									'character' && asset.role}
								· {asset.role}{/if}
						</p>
						{#if note}
							<p class="muted small">{note}</p>
						{/if}
						<p class="row used-row">
							<input
								id="used-in-videos-{asset.id}"
								type="checkbox"
								checked={asset.active}
								disabled={blocked || busyId !== null}
								onchange={(event) =>
									void setUsed(asset, event.currentTarget as HTMLInputElement)}
							/>
							<label for="used-in-videos-{asset.id}">Used in new videos</label>
							{#if busyId === asset.id}<span class="muted small">Saving…</span>{/if}
						</p>
					</div>
				</article>
			{/each}
		</div>
	{:else if !blocked}
		<p>
			None yet. Add a character who can appear again and again, or a setting — a place your
			videos keep coming back to.
		</p>
	{/if}

	{#if !blocked}
		<p class="row">
			<a class="btn" href="/pipelines/{pipelineId}/assets/new?kind=character">Add a character</a>
			<a class="btn" href="/pipelines/{pipelineId}/assets/new?kind=environment">Add a setting</a>
		</p>
	{/if}
</section>

<style>
	.cast-list {
		display: grid;
		gap: 1rem;
		grid-template-columns: 1fr;
	}

	@media (min-width: 720px) {
		.cast-list {
			grid-template-columns: 1fr 1fr;
		}
	}

	.cast-card {
		display: flex;
		gap: 0.9rem;
		align-items: flex-start;
		border: 1px solid var(--line);
		border-radius: 10px;
		padding: 0.8rem 0.9rem;
	}

	.cast-picture {
		width: 4rem;
		aspect-ratio: 9 / 16;
		object-fit: cover;
		border-radius: 8px;
		border: 1px solid var(--line);
		flex: none;
	}

	.no-picture {
		width: 4rem;
		aspect-ratio: 9 / 16;
		border: 1px dashed #9db3a7;
		border-radius: 8px;
		display: flex;
		align-items: center;
		justify-content: center;
		text-align: center;
		color: var(--ink-soft);
		font-size: 0.85rem;
		padding: 0.3rem;
		flex: none;
	}

	.cast-body {
		flex: 1;
		min-width: 0;
	}

	.cast-body h3 {
		margin: 0;
	}

	.used-row label {
		font-weight: 600;
	}

	.greyed {
		background: var(--grey-bg);
		color: var(--grey-ink);
	}

	.greyed img {
		filter: grayscale(1);
		opacity: 0.6;
	}

	/* The plain grey badge would vanish on the grey card. */
	.greyed .badge {
		background: var(--paper);
		color: var(--grey-ink);
	}

	.google-only {
		background: var(--amber-bg);
		border: 1px solid var(--amber-line);
		color: var(--amber-ink);
		border-radius: 10px;
		padding: 0.75rem 1rem;
	}

	.google-only p:last-child {
		margin-bottom: 0;
	}

	.google-only a {
		color: inherit;
		font-weight: 700;
	}
</style>
