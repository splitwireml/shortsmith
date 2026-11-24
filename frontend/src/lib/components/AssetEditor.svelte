<script lang="ts">
	// The page for one character or one setting: its words at the top,
	// then each part (pictures, voice) made on its own below. Saving
	// the words and making a part are separate; Make saves first.
	import { goto } from '$app/navigation';
	import { api } from '$lib/api';
	import { assetState, assetStateLine, inputFromAsset, isPracticeVoice } from '$lib/assets';
	import Field from '$lib/components/Field.svelte';
	import PicturePart from '$lib/components/PicturePart.svelte';
	import VoicePart from '$lib/components/VoicePart.svelte';
	import { practiceState, refreshPractice } from '$lib/practice.svelte';
	import type { Asset, AssetInput, AssetKind, Pipeline } from '$lib/types';
	import { onMount } from 'svelte';

	type Aspect = 'appearance' | 'style' | 'voice';

	type Props = {
		pipelineId: string;
		assetId?: string;
		initialKind?: AssetKind;
	};

	let { pipelineId, assetId, initialKind = 'character' }: Props = $props();

	function blankForm(kind: AssetKind): AssetInput {
		return {
			kind,
			name: '',
			role: '',
			description: '',
			appearance_prompt: '',
			style_prompt: '',
			voice_prompt: '',
			voice_gender: '',
			voice_language: 'en-US',
			active: true
		};
	}

	// The kind is fixed for as long as this editor is shown; the new
	// page remounts the editor if the kind in its address changes.
	// svelte-ignore state_referenced_locally
	let form = $state<AssetInput>(blankForm(initialKind));
	let saved = $state<Asset | null>(null);
	let recipeName = $state('');
	let loading = $state(true);
	let loadError = $state('');
	let notice = $state('');
	let saveError = $state('');
	let aspectErrors = $state<Partial<Record<Aspect, string>>>({});
	let saving = $state(false);
	let busyAspect = $state<Aspect | ''>('');
	let deleting = $state(false);
	// One per part, bumped when that part is made again so its new
	// picture or sample is fetched afresh instead of replayed from
	// cache — without disturbing the other parts.
	let mediaVersions = $state<Record<Aspect, number>>({ appearance: 0, style: 0, voice: 0 });

	const isCharacter = $derived(form.kind === 'character');
	const busy = $derived(saving || busyAspect !== '' || deleting);
	const readiness = $derived(
		assetState({ appearance_key: saved?.appearance_key ?? null }, practiceState.on)
	);
	const readinessLine = $derived(
		assetStateLine(
			{ appearance_key: saved?.appearance_key ?? null, kind: form.kind },
			practiceState.on
		)
	);
	const picturePrice = $derived(
		practiceState.on
			? 'Free in practice mode'
			: 'About $0.03 each time you make this picture'
	);
	const voicePrice = $derived(
		practiceState.on ? 'Free in practice mode' : 'A few cents each time you make this voice'
	);
	const heading = $derived(
		saved
			? saved.name || (isCharacter ? 'Character' : 'Setting')
			: isCharacter
				? 'Add a character'
				: 'Add a setting'
	);

	function madeMessage(aspect: Aspect, updated: Asset): string {
		if (aspect === 'voice') {
			return isPracticeVoice(updated.voice_id)
				? 'The practice voice has been made. The sample below plays a test tone.'
				: 'The voice has been made. Press play below to hear how it sounds.';
		}
		if (aspect === 'style') return 'The style picture has been made.';
		return updated.kind === 'environment'
			? 'The look picture has been made.'
			: 'The appearance picture has been made.';
	}

	// The same words the server uses when a part's description is empty.
	function emptyPromptMessage(aspect: Aspect): string {
		const word = form.kind === 'environment' ? 'look' : aspect;
		return `Describe the ${word} first.`;
	}

	function promptFor(aspect: Aspect): string {
		if (aspect === 'appearance') return form.appearance_prompt;
		if (aspect === 'style') return form.style_prompt;
		return form.voice_prompt;
	}

	async function load() {
		loading = true;
		try {
			const recipe = await api.get<Pipeline>(`/pipelines/${pipelineId}`);
			recipeName = recipe.name;
			if (assetId !== undefined) {
				const found = (recipe.assets ?? []).find((entry) => entry.id === Number(assetId));
				if (!found) {
					loadError = 'That character or setting could not be found. It may have been deleted.';
					return;
				}
				saved = found;
				form = inputFromAsset(found);
			}
			loadError = '';
		} catch (caught) {
			loadError =
				caught instanceof Error ? caught.message : 'This page could not be loaded. Try again.';
		} finally {
			loading = false;
		}
	}

	// Saves the words (creating this character or setting on the first
	// save) and returns what the server now holds.
	async function ensureSaved(): Promise<Asset> {
		if (!form.name.trim()) throw new Error('Give this a name first.');
		const payload: AssetInput = { ...form, name: form.name.trim() };
		if (payload.kind === 'environment') {
			payload.role = '';
			payload.style_prompt = '';
			payload.voice_prompt = '';
			payload.voice_gender = '';
		}
		const result =
			saved === null
				? await api.post<Asset>(`/pipelines/${pipelineId}/assets`, payload)
				: await api.put<Asset>(`/assets/${saved.id}`, payload);
		saved = result;
		form = inputFromAsset(result);
		return result;
	}

	async function saveWords() {
		if (busy) return;
		saving = true;
		saveError = '';
		notice = '';
		const wasNew = saved === null;
		try {
			const result = await ensureSaved();
			if (wasNew) {
				await goto(`/pipelines/${pipelineId}/assets/${result.id}`);
			} else {
				notice = 'Your words have been saved.';
			}
		} catch (caught) {
			saveError =
				caught instanceof Error ? caught.message : 'Your words could not be saved. Try again.';
		} finally {
			saving = false;
		}
	}

	async function make(aspect: Aspect) {
		if (busy) return;
		aspectErrors = { ...aspectErrors, [aspect]: undefined };
		saveError = '';
		notice = '';
		// Check this part's words before saving anything, so pressing
		// Make too soon never leaves a half-made draft behind.
		if (!promptFor(aspect).trim()) {
			aspectErrors = { ...aspectErrors, [aspect]: emptyPromptMessage(aspect) };
			return;
		}
		busyAspect = aspect;
		const wasNew = saved === null;
		let current: Asset;
		try {
			// Make saves any changed words first, so the part is always
			// made from what is written on this page.
			current = await ensureSaved();
		} catch (caught) {
			aspectErrors = {
				...aspectErrors,
				[aspect]:
					caught instanceof Error ? caught.message : 'Your words could not be saved. Try again.'
			};
			busyAspect = '';
			return;
		}
		try {
			const updated = await api.post<Asset>(`/assets/${current.id}/make/${aspect}`);
			saved = updated;
			mediaVersions = { ...mediaVersions, [aspect]: mediaVersions[aspect] + 1 };
			if (wasNew) {
				await goto(`/pipelines/${pipelineId}/assets/${updated.id}`);
			} else {
				notice = madeMessage(aspect, updated);
			}
		} catch (caught) {
			aspectErrors = {
				...aspectErrors,
				[aspect]:
					caught instanceof Error ? caught.message : 'That could not be made just now. Try again.'
			};
			// The words above did save; say so, or a first Make that
			// fails looks as if nothing was kept at all.
			if (wasNew) {
				notice = `Your words for “${current.name}” have been saved. This part could not be made yet — the reason is beside it below.`;
			}
		} finally {
			busyAspect = '';
		}
	}

	async function deleteThis() {
		if (!saved || busy) return;
		const detail = isCharacter
			? 'Its pictures and voice will be removed.'
			: 'Its picture will be removed.';
		if (!confirm(`Delete “${saved.name}”? ${detail} Videos already made are kept.`)) return;
		deleting = true;
		saveError = '';
		try {
			await api.del(`/assets/${saved.id}`);
			await goto(`/pipelines/${pipelineId}`);
		} catch (caught) {
			saveError =
				caught instanceof Error ? caught.message : 'This could not be deleted. Try again.';
			deleting = false;
		}
	}

	onMount(() => {
		void refreshPractice();
		void load();
	});
</script>

<div class="container stack">
	<p>
		<a href="/pipelines/{pipelineId}">
			← Back to {recipeName ? `the recipe “${recipeName}”` : 'the recipe'}
		</a>
	</p>

	{#if loading}
		<p class="muted">Loading…</p>
	{/if}
	{#if loadError}
		<div class="error-box">
			<p>{loadError}</p>
			<p>
				<a class="btn btn-small" href="/pipelines/{pipelineId}">Back to the recipe</a>
			</p>
		</div>
	{/if}

	{#if !loading && !loadError}
		<div>
			<h1>{heading}</h1>
			<p class="lede">
				{isCharacter
					? 'A character who can appear in videos from this recipe again and again. Fill in who they are, then make each part below on its own.'
					: 'A place videos from this recipe can keep coming back to. Say what it is like, then make its look below.'}
			</p>
		</div>

		<div
			class="state-banner {readiness === 'ready'
				? 'state-ready'
				: readiness === 'practice-only'
					? 'state-practice'
					: 'state-not-ready'}"
		>
			<p><strong>{readinessLine}</strong></p>
		</div>

		{#if notice}
			<div class="notice"><p>{notice}</p></div>
		{/if}

		<section class="card">
			<h2>{isCharacter ? 'Who they are' : 'About this place'}</h2>

			<Field
				label="Name"
				help={isCharacter
					? 'A short name so you can tell your characters apart, such as “Mira”. Plans for new videos use this name.'
					: 'A short name so you can tell your settings apart, such as “Old library”. Plans for new videos use this name.'}
				id="field-character-name"
				inputId="input-character-name"
			>
				<input
					id="input-character-name"
					bind:value={form.name}
					required
					disabled={busy}
					placeholder={isCharacter ? 'e.g. Mira' : 'e.g. Old library'}
				/>
			</Field>

			{#if isCharacter}
				<Field
					label="Role"
					help="Their part in the videos, such as “narrator fox” or “the cheerful shopkeeper”. A few words is plenty."
					id="field-character-role"
					inputId="input-character-role"
				>
					<input
						id="input-character-role"
						bind:value={form.role}
						disabled={busy}
						placeholder="e.g. Narrator fox"
					/>
				</Field>

				<Field
					label="Characteristics"
					help="What they are like, such as “kind, curious, a little clumsy”. Stories they appear in are shaped to stay true to this."
					id="field-characteristics"
					inputId="input-characteristics"
				>
					<textarea
						id="input-characteristics"
						bind:value={form.description}
						disabled={busy}
						placeholder="e.g. Kind, curious, a little clumsy"
					></textarea>
				</Field>
			{:else}
				<Field
					label="Where the story happens"
					help="Where stories from this recipe happen and what it feels like to be there, such as “a small library after closing — quiet, dusty and a little eerie”. This is read when a new video is planned; what the picture itself should show goes in the Look box below."
					id="field-setting-description"
					inputId="input-setting-description"
				>
					<textarea
						id="input-setting-description"
						bind:value={form.description}
						disabled={busy}
						placeholder="e.g. A small library after closing — quiet, dusty and a little eerie"
					></textarea>
				</Field>
			{/if}

			{#if saveError}
				<div class="error-box"><p>{saveError}</p></div>
			{/if}
			<p class="row">
				<button class="btn btn-primary" disabled={busy} onclick={saveWords}>
					{saving ? 'Saving…' : saved ? 'Save these words' : 'Save'}
				</button>
			</p>
			<p class="muted small">
				Saving keeps these words. Making a picture or a voice below is separate, and each
				Make button saves these words first.
			</p>
		</section>

		{#if isCharacter}
			<PicturePart
				id="make-appearance"
				title="Appearance — how they look"
				intro="One clear picture of this character on a plain background, facing the camera. New videos use this picture to keep them looking the same. This is the part that makes a character ready."
				promptLabel="Describe how they look"
				promptHelp="Their shape, colours and the things people would recognise them by, such as “a small red fox in a green scarf, big friendly eyes”. The recipe's own look for its pictures is added for you."
				placeholder="e.g. A small red fox in a green scarf, big friendly eyes"
				inputId="input-appearance-prompt"
				bind:prompt={form.appearance_prompt}
				pictureKey={saved?.appearance_key ?? null}
				version={mediaVersions.appearance}
				pictureAlt={`Appearance picture of ${saved?.name || form.name || 'this character'}`}
				priceHint={picturePrice}
				busy={busyAspect === 'appearance'}
				disabled={busy}
				error={aspectErrors.appearance ?? ''}
				onMake={() => void make('appearance')}
			/>

			<PicturePart
				id="make-style"
				title="Style — outfit and styling"
				intro="The same character in the outfit and styling you describe. This part is optional."
				note="Make the appearance first if you can — the style picture then starts from it, so it is still the same character."
				promptLabel="Describe the outfit and styling"
				promptHelp="Clothes, colours and anything they always wear or carry, such as “a yellow raincoat and red boots”."
				placeholder="e.g. A yellow raincoat and red boots"
				inputId="input-style-prompt"
				bind:prompt={form.style_prompt}
				pictureKey={saved?.style_key ?? null}
				version={mediaVersions.style}
				pictureAlt={`Style picture of ${saved?.name || form.name || 'this character'}`}
				priceHint={picturePrice}
				busy={busyAspect === 'style'}
				disabled={busy}
				error={aspectErrors.style ?? ''}
				onMake={() => void make('style')}
			/>

			<VoicePart
				bind:prompt={form.voice_prompt}
				bind:gender={form.voice_gender}
				bind:language={form.voice_language}
				sampleKey={saved?.voice_sample_key ?? null}
				version={mediaVersions.voice}
				voiceId={saved?.voice_id ?? null}
				priceHint={voicePrice}
				busy={busyAspect === 'voice'}
				disabled={busy}
				error={aspectErrors.voice ?? ''}
				onMake={() => void make('voice')}
			/>
		{:else}
			<PicturePart
				id="make-look"
				title="Look"
				intro="One picture of this place, with no people in it. New videos use this picture to keep the place looking the same. This is the part that makes a setting ready."
				promptLabel="What the picture should show"
				promptHelp="Only what can be seen in the picture: where it is seen from, what is in it and the light, such as “the library seen from the door, tall shelves either side and two lit reading lamps”. The recipe's own look for its pictures is added for you."
				placeholder="e.g. The library seen from the door: tall shelves and two lit reading lamps"
				inputId="input-look-prompt"
				bind:prompt={form.appearance_prompt}
				pictureKey={saved?.appearance_key ?? null}
				version={mediaVersions.appearance}
				pictureAlt={`Picture of ${saved?.name || form.name || 'this setting'}`}
				priceHint={picturePrice}
				busy={busyAspect === 'appearance'}
				disabled={busy}
				error={aspectErrors.appearance ?? ''}
				onMake={() => void make('appearance')}
			/>
		{/if}

		{#if saved}
			<section class="card">
				<h2>Delete {saved.name}</h2>
				<p class="muted">
					{isCharacter
						? 'Removes this character, its pictures and its voice. Videos already made, and the money spent on them, are kept.'
						: 'Removes this setting and its picture. Videos already made, and the money spent on them, are kept.'}
				</p>
				<p>
					<button class="btn btn-danger" disabled={busy} onclick={deleteThis}>
						{deleting
							? 'Deleting…'
							: isCharacter
								? 'Delete this character'
								: 'Delete this setting'}
					</button>
				</p>
			</section>
		{/if}
	{/if}
</div>

<style>
	.state-banner {
		border-radius: 10px;
		padding: 0.75rem 1rem;
		border: 1px solid var(--line);
	}

	.state-banner p {
		margin: 0;
	}

	.state-ready {
		background: var(--green-bg);
		border-color: var(--green-ink);
		color: var(--green-ink);
	}

	.state-practice {
		background: var(--amber-bg);
		border-color: var(--amber-line);
		color: var(--amber-ink);
	}

	.state-not-ready {
		background: var(--paper);
	}
</style>
