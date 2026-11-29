<script lang="ts">
	import { api } from '$lib/api';
	import Field from '$lib/components/ui/Field.svelte';
	import type { KeyStatus } from '$lib/types';
	import { onMount } from 'svelte';

	const rows = [
		{ name: 'gemini', label: 'Gemini (Google) — needed to make videos' },
		{ name: 'openrouter', label: 'OpenRouter' },
		{ name: 'sunra', label: 'Sunra' },
		{ name: 'openai', label: 'OpenAI, or a server that works like it' }
	] as const;
	let status = $state.raw<KeyStatus | null>(null);
	let keys = $state({ gemini: '', openrouter: '', sunra: '', openai: '' });
	let address = $state('');
	let loading = $state(true);
	let saving = $state(false);
	let error = $state('');
	let saved = $state(false);
	let changed = $derived.by(() => {
		const payload: Record<string, string> = {};
		if (!status) return payload;
		for (const { name } of rows) {
			if (keys[name] !== '') payload[name] = keys[name];
		}
		if (address !== status.openai_base_url) payload.openai_base_url = address;
		return payload;
	});
	let canSave = $derived(Object.keys(changed).length > 0);

	async function load() {
		loading = true;
		error = '';
		try {
			status = await api.get<KeyStatus>('/settings/keys');
			address = status.openai_base_url;
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'API keys could not be loaded.';
		} finally {
			loading = false;
		}
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (saving || !canSave) return;
		saving = true;
		error = '';
		saved = false;
		try {
			status = await api.put<KeyStatus>('/settings/keys', changed);
			for (const { name } of rows) keys[name] = '';
			address = status.openai_base_url;
			saved = true;
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'API keys could not be saved.';
		} finally {
			saving = false;
		}
	}

	onMount(load);
</script>

<section class="card" id="api-keys">
	<h2>API keys</h2>
	{#if error}
		<p class="error-box" role="alert">{error}</p>
	{/if}
	{#if loading}
		<p class="muted">Loading…</p>
	{:else if status}
		<form onsubmit={save} autocomplete="off">
			<Field
				label="Keys for making videos"
				help="Paste a key to save it on this computer and start using it right away. Shortsmith never shows saved keys again, and you only need keys for the services you use."
			>
				<div class="stack">
					{#each rows as { name, label } (name)}
						<div>
							<div class="row key-label">
								<label for="key-{name}">{label}</label>
								<span id="key-{name}-status" class={['badge', status[name] && 'badge-ok']}>
									{status[name] ? 'Saved' : 'Not set'}
								</span>
							</div>
							<input
								id="key-{name}"
								type="password"
								autocomplete="off"
								aria-describedby="key-{name}-status"
								disabled={saving}
								bind:value={keys[name]}
							/>
						</div>
					{/each}
					<div>
						<label class="key-label" for="openai-server-address">OpenAI server address</label>
						<input
							id="openai-server-address"
							type="text"
							autocomplete="off"
							spellcheck={false}
							disabled={saving}
							bind:value={address}
						/>
					</div>
				</div>
			</Field>
			<div class="row">
				<button class="btn btn-primary" type="submit" disabled={saving || !canSave}>
					{saving ? 'Saving…' : 'Save API keys'}
				</button>
				<span role="status">{saved && !canSave ? 'Saved.' : ''}</span>
			</div>
		</form>
	{:else}
		<button class="btn btn-small" type="button" onclick={load}>Try again</button>
	{/if}
</section>

<style>
	.key-label {
		margin-bottom: 0.3rem;
		font-weight: 700;
	}

	label.key-label {
		display: block;
	}
</style>
