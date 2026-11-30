<script lang="ts">
	import { api } from '$lib/api';
	import Badge from './ui/Badge.svelte';
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';
	import SettingRow from './ui/SettingRow.svelte';
	import type { KeyStatus } from '$lib/types';
	import { onMount } from 'svelte';

	const rows = [
		{ name: 'gemini', label: 'Gemini key' },
		{ name: 'openrouter', label: 'OpenRouter key' },
		{ name: 'sunra', label: 'Sunra key' },
		{ name: 'openai', label: 'OpenAI key' }
	] as const;
	const keyFields = [...rows.map((row) => row.name), 'openai_compatible'] as const;
	let status = $state.raw<KeyStatus | null>(null);
	// onstatus hands each fresh answer back to the page, so the model
	// picker's "not set up" tags clear as soon as a key is saved here.
	let { keys = $bindable(), address = $bindable(), onstatus }: {
		keys: Record<(typeof keyFields)[number], string>; address: string | null;
		onstatus?: (status: KeyStatus) => void;
	} = $props();
	let loading = $state(true);
	let saving = $state(false);
	let error = $state('');
	let saved = $state(false);
	let changed = $derived.by(() => {
		const payload: Record<string, string> = {};
		if (!status) return payload;
		for (const name of keyFields) {
			if (keys[name] !== '') payload[name] = keys[name];
		}
		if (address !== null && address !== status.openai_compatible_base_url) {
			payload.openai_compatible_base_url = address;
		}
		return payload;
	});
	let canSave = $derived(Object.keys(changed).length > 0);

	async function load() {
		loading = true;
		error = '';
		try {
			status = await api.get<KeyStatus>('/settings/keys');
			onstatus?.(status);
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
		const payload = changed;
		try {
			status = await api.put<KeyStatus>('/settings/keys', payload);
			onstatus?.(status);
			for (const name of keyFields) keys[name] = '';
			if (address === payload.openai_compatible_base_url) address = null;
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
	<p class="muted small">Paste a key to save it on this computer and start using it right away.
		Shortsmith never shows saved keys again, and you only need keys for the services you use.</p>
	{#if error}<Notice tone="error">{error}</Notice>{/if}
	{#if loading}
		<p class="muted">Loading…</p>
	{:else if status}
		<form onsubmit={save} autocomplete="off">
			{#each rows as { name, label } (name)}
				<SettingRow {label} inputId="key-{name}">
					<div class="key-control">
						<span id="key-{name}-status"><Badge tone={status[name] ? 'ok' : 'neutral'}
							mark={status[name] ? 'check' : 'dot'}>{status[name] ? 'Saved' : 'Not set'}</Badge></span>
						<input id="key-{name}" type="password" autocomplete="off" aria-describedby="key-{name}-status"
							placeholder={status[name] ? 'Paste a new key to replace it' : 'Paste a key'}
							disabled={saving} bind:value={keys[name]} />
					</div>
				</SettingRow>
			{/each}
			<SettingRow label="Your own server" inputId="openai-compatible-server-address"
				hint="Address of any OpenAI-compatible server (Ollama, LM Studio, vLLM, LiteLLM). Leave the key blank if your server needs none. Moving to another server clears the saved key, so paste the new server's key with it.">
				<div class="server-fields">
					<input id="openai-compatible-server-address" type="text" autocomplete="off" spellcheck={false} disabled={saving}
						placeholder="http://127.0.0.1:11434/v1"
						bind:value={() => address ?? status?.openai_compatible_base_url ?? '', (value) => (address = value === status?.openai_compatible_base_url ? null : value)} />
					<div class="key-control">
						<span id="key-openai_compatible-status"><Badge tone={status.openai_compatible ? 'ok' : 'neutral'}
							mark={status.openai_compatible ? 'check' : 'dot'}>{status.openai_compatible ? 'Saved' : 'Optional'}</Badge></span>
						<input id="key-openai_compatible" type="password" autocomplete="off" aria-label="Your own server key (optional)"
							aria-describedby="key-openai_compatible-status"
							placeholder={status.openai_compatible ? 'Paste a new key to replace it' : 'Key (optional)'}
							disabled={saving} bind:value={keys.openai_compatible} />
					</div>
				</div>
			</SettingRow>
			<div class="row footer">
				<Button variant="primary" size="lg" type="submit" disabled={saving || !canSave}>
					{saving ? 'Saving…' : 'Save API keys'}
				</Button>
				<span role="status">{saved && !canSave ? 'Saved.' : ''}</span>
			</div>
		</form>
	{:else}
		<Button onclick={load}>Try again</Button>
	{/if}
</section>

<style>
	section { padding: 22px 24px; }
	form { margin-top: 14px; }
	form :global(.words) { flex-basis: 170px; }
	form :global(.control) { flex-basis: 240px; max-width: 420px; min-width: 0; }
	.key-control { display: flex; align-items: center; gap: 8px; }
	.key-control span { flex: none; }
	.key-control input { min-width: 0; }
	.server-fields { display: grid; gap: 8px; }
	.footer { padding-top: 16px; border-top: 1px solid var(--line-soft); }
	@media (width < 860px) { section { padding: 16px; } }
</style>
