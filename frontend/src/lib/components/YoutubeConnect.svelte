<script lang="ts">
	// The one YouTube connection display, shared by Settings and the
	// setup guide: it loads the connection, offers Connect/Reconnect
	// (waiting for the browser sign-in to land), and reports each new
	// status to the page. Expiry is checked first: an expired sign-in
	// comes back as connected:false with needs_reconnect:true.
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';
	import SettingRow from './ui/SettingRow.svelte';
	import GoogleClientForm from './GoogleClientForm.svelte';
	import { api } from '$lib/api';
	import type { YoutubeStatus } from '$lib/types';
	import { waitForYoutube } from '$lib/youtube';
	import { onMount } from 'svelte';

	let {
		showDisconnect = false,
		disabled = false,
		onChange
	}: {
		showDisconnect?: boolean;
		disabled?: boolean;
		onChange?: (status: YoutubeStatus | null) => void;
	} = $props();

	let status = $state<YoutubeStatus | null>(null);
	let unavailable = $state(false);
	let busy = $state(false);
	let message = $state('');
	let editing = $state(false);
	const showForm = $derived(status !== null && (!status.can_connect || editing));

	async function load() {
		try {
			status = await api.get<YoutubeStatus>('/youtube/status');
			unavailable = false;
		} catch {
			status = null;
			unavailable = true;
		}
		onChange?.(status);
	}

	async function saveDetails(google_client_id: string, google_client_secret: string) {
		busy = true;
		message = '';
		try {
			await api.put('/settings/keys', { google_client_id, google_client_secret });
			editing = false;
			await load();
			message = status?.connected
				? 'Google sign-in details saved. Your current connection stays. Shortsmith will use the new details the next time you connect.'
				: 'Google sign-in details saved. Press Connect YouTube to sign in.';
		} finally {
			busy = false;
		}
	}

	async function connect() {
		if (busy || disabled) return;
		busy = true;
		message = 'A Google sign-in page should open. Sign in there, then come back here.';
		try {
			await api.post('/youtube/connect');
			// Sign-in finishes in the browser tab it opened; wait for it here.
			message =
				'Waiting for the Google sign-in to finish. This page updates itself when it lands.';
			status = (await waitForYoutube()) ?? status;
			unavailable = status === null;
			onChange?.(status);
			message =
				status?.connected && !status.needs_reconnect
					? 'YouTube is connected.'
					: 'Signing in has not finished yet. Finish it in the Google tab, or press the button to try again. If you did finish signing in, your Google client ID or secret may be wrong. Use Change Google sign-in details to update them.';
		} catch (caught) {
			message = caught instanceof Error ? caught.message
				: 'YouTube could not be connected just now. Try again in a moment.';
		} finally {
			busy = false;
		}
	}

	async function disconnect() {
		if (busy || disabled) return;
		busy = true;
		message = '';
		try {
			await api.post('/youtube/disconnect');
			await load();
			message =
				'YouTube has been disconnected. Nothing will be uploaded until you connect again.';
		} catch (caught) {
			message = caught instanceof Error ? caught.message
				: 'YouTube could not be disconnected just now. Try again in a moment.';
		} finally {
			busy = false;
		}
	}

	onMount(load);
</script>

{#snippet actions()}
	<div class="row">
		{#if !showForm}
			<Button variant={!showDisconnect && !unavailable && !status?.connected ? 'primary' : 'secondary'}
				disabled={busy || disabled || (!status && !unavailable)} onclick={unavailable ? load : connect}>
				{unavailable ? 'Check again' : !status ? 'Checking…' : busy ? 'Opening sign-in…' : status.needs_reconnect
					? 'Reconnect YouTube' : status.connected ? 'Reconnect' : 'Connect YouTube'}
			</Button>
		{/if}
		{#if status?.connected && !status.needs_reconnect && showDisconnect}
			<Button variant="danger" disabled={busy || disabled} onclick={disconnect}>Disconnect</Button>
		{/if}
	</div>
{/snippet}

<div id="youtube-connect" class:in-setup={!showDisconnect}>
	{#if showDisconnect || unavailable || status?.needs_reconnect || status?.connected}
		<div class="connection">
			<SettingRow
				label={unavailable ? 'The YouTube connection could not be checked' : status?.needs_reconnect
					? `The connection has expired${status.channel_title ? ` for “${status.channel_title}”` : ''}`
					: status?.connected ? `Connected${status.channel_title ? ` to “${status.channel_title}”` : ''}` : 'Not connected yet'}
				hint={unavailable ? 'Everything else works as normal. Try again in a moment.'
					: status?.connected ? 'Videos you approve are uploaded to this channel.'
					: status?.can_connect === false ? 'Save the Google details below, then press Connect YouTube. You can practise first.'
					: status?.needs_reconnect ? 'Reconnect to carry on publishing. Nothing is lost.'
					: 'Connect when you are ready to publish. You can practise first.'}>
				{@render actions()}
			</SettingRow>
		</div>
	{:else}
		{@render actions()}
	{/if}
	{#if showForm}
		<GoogleClientForm disabled={busy || disabled} onSave={saveDetails}
			onCancel={editing && status?.can_connect ? () => (editing = false) : undefined} />
	{:else if status?.can_connect}
		<Button variant="link" size="sm" disabled={busy || disabled} onclick={() => (editing = true)}>
			Change Google sign-in details
		</Button>
	{/if}
	{#if message}<Notice>{message}</Notice>{/if}
</div>

<style>
	.in-setup { display: grid; gap: inherit; }
	.connection { padding: 0 16px; background: var(--bg); border-radius: var(--radius-tile); }
	.connection :global(.setting) { border-top: 0; }
	.connection :global(.control) { max-width: none; flex: 0 1 auto; }
</style>
