<script lang="ts">
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';

	let { disabled, onSave, onCancel }: {
		disabled: boolean;
		onSave: (id: string, secret: string) => Promise<void>;
		onCancel?: () => void;
	} = $props();

	let clientId = $state('');
	let secret = $state('');
	let idInput: HTMLInputElement;
	let secretInput: HTMLInputElement;
	let error = $state('');

	async function save() {
		if (disabled || !idInput.reportValidity() || !secretInput.reportValidity()) return;
		error = '';
		try {
			await onSave(clientId, secret);
			clientId = secret = '';
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'The sign-in details could not be saved. Try again.';
		}
	}

	function handleEnter(event: KeyboardEvent) {
		if (event.key !== 'Enter' || event.isComposing) return;
		event.preventDefault();
		void save();
	}
</script>

<!-- The setup guide already wraps its steps in a form. -->
<fieldset {disabled}>
	<legend>Google sign-in details</legend>
	<details>
		<summary>Where do I get these details?</summary>
		<ol>
			<li>Open the <a href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noreferrer">Google Cloud console</a> and create a project.</li>
			<li>In the API Library, enable YouTube Data API v3 and YouTube Analytics API.</li>
			<li>Set up the OAuth consent screen for an External audience and add your Google account as a test user.</li>
			<li>Under Credentials, create an OAuth client ID and choose Desktop app.</li>
			<li>Copy the client ID and secret from Google into the boxes below.</li>
		</ol>
	</details>
	<label for="youtube-google-client-id">Google client ID</label>
	<input id="youtube-google-client-id" type="text" required autocomplete="off" spellcheck={false}
		bind:this={idInput} bind:value={clientId} onkeydown={handleEnter} />
	<label for="youtube-google-client-secret">Google client secret</label>
	<input id="youtube-google-client-secret" type="password" required autocomplete="off"
		bind:this={secretInput} bind:value={secret} onkeydown={handleEnter} />
	<div class="row">
		<Button variant="primary" {disabled} onclick={save}>Save</Button>
		{#if onCancel}<Button variant="link" {disabled} onclick={onCancel}>Cancel</Button>{/if}
	</div>
	{#if error}<Notice tone="error">{error}</Notice>{/if}
</fieldset>

<style>
	fieldset { border: 0; margin: 12px 0; padding: 0; min-width: 0; display: grid; gap: 8px; }
	legend { font-weight: 600; padding: 0; margin-bottom: 6px; }
	details { color: var(--ink-muted); font-size: var(--text-sm); }
	summary { cursor: pointer; }
	ol { padding-left: 22px; }
	label { font-size: var(--text-sm); font-weight: 600; }
</style>
