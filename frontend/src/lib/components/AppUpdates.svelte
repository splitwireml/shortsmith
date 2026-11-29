<script lang="ts">
	import { api } from '$lib/api';
	import Field from '$lib/components/ui/Field.svelte';
	import type { Settings, UpdateInfo } from '$lib/types';
	import { onMount } from 'svelte';

	let info = $state.raw<UpdateInfo | null>(null);
	let autoUpdate = $state<boolean | null>(null);
	let working = $state(false);
	let restarting = $state(false);
	let error = $state('');
	let mounted = false;
	let stopWaiting = () => {};

	onMount(() => {
		mounted = true;
		void api.get<UpdateInfo>('/updates').then((value) => (info ??= value)).catch(() => {});
		void api.get<Settings>('/settings')
			.then((value) => (autoUpdate = value.auto_update ?? null))
			.catch(() => {});
		return () => {
			mounted = false;
			stopWaiting();
		};
	});

	async function checkNow() {
		working = true;
		error = '';
		try {
			info = await api.post<UpdateInfo>('/updates/check');
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'Shortsmith could not check for updates.';
		} finally {
			working = false;
		}
	}

	async function saveAutoUpdate(enabled: boolean) {
		working = true;
		error = '';
		const before = autoUpdate;
		autoUpdate = enabled;
		try {
			const saved = await api.put<Settings>('/settings', { auto_update: enabled });
			autoUpdate = saved.auto_update;
		} catch (caught) {
			autoUpdate = before;
			error = caught instanceof Error ? caught.message : 'The update setting could not be saved.';
		} finally {
			working = false;
		}
	}

	function waitForRestart(startedAt: string) {
		restarting = true;
		let waiting = true;
		let polling = false;
		const interval = setInterval(async () => {
			if (polling) return;
			polling = true;
			try {
				const current = await api.get<UpdateInfo>('/updates');
				if (waiting && current.started_at && current.started_at !== startedAt) {
					stopWaiting();
					location.reload();
				}
			} catch {
				// A server that is still restarting may not answer yet.
			} finally {
				polling = false;
			}
		}, 1000);
		const deadline = setTimeout(() => {
			stopWaiting();
			restarting = false;
			error = "Shortsmith didn't come back. Look at the Terminal window, or start it again.";
		}, 3 * 60 * 1000);
		stopWaiting = () => {
			waiting = false;
			clearInterval(interval);
			clearTimeout(deadline);
		};
	}

	async function restart(path: '/restart' | '/updates/apply') {
		if (!info) return;
		const startedAt = info.started_at;
		working = true;
		error = '';
		try {
			await api.post(path);
			if (mounted) waitForRestart(startedAt);
		} catch (caught) {
			error = caught instanceof Error ? caught.message : 'Shortsmith could not restart.';
		} finally {
			working = false;
		}
	}

	const date = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium' });
	const time = new Intl.DateTimeFormat('en-GB', { timeStyle: 'short' });
</script>

<section class="card stack" id="app-updates">
	<h2>Shortsmith itself</h2>
	{#if info?.version || info?.checked_at}
		<p>
			{#if info.version}
				You have version {info.version}{info.version_date ? ` from ${date.format(new Date(info.version_date))}` : ''}.
			{/if}
			{#if info.checked_at}Last checked {time.format(new Date(info.checked_at))}.{/if}
		</p>
	{/if}
	{#if info?.problem}
		<p>{info.problem}</p>
	{/if}
	{#if info?.can_update !== false}
		<div><button class="btn" disabled={working || restarting} onclick={checkNow}>Check now</button></div>
	{/if}
	{#if info && info.behind > 0}
		<div>
			<p>{info.behind} {info.behind === 1 ? 'change is' : 'changes are'} waiting:</p>
			<ul>
				{#each info.changes as subject, index (`${index}-${subject}`)}
					<li>{subject}</li>
				{/each}
			</ul>
			{#if !info.problem}
				<button class="btn btn-primary" disabled={working || restarting} onclick={() => restart('/updates/apply')}>
					Update and restart
				</button>
			{/if}
		</div>
	{/if}
	<Field
		label="Update by itself when nothing is being made"
		help="Shortsmith checks GitHub every hour. Turn this on to install updates automatically when no video is being made or uploaded. It restarts and goes back to the version before if the update doesn't start. Copies downloaded as a ZIP can't update themselves."
		inputId="input-auto-update"
	>
		<input
			id="input-auto-update"
			type="checkbox"
			role="switch"
			checked={autoUpdate === true}
			disabled={working || restarting || autoUpdate === null || !info || info.can_update === false}
			onchange={(event) => void saveAutoUpdate(event.currentTarget.checked)}
		/>
	</Field>
	<div class="row">
		<button class="btn" disabled={working || restarting || !info} onclick={() => restart('/restart')}>
			Restart Shortsmith
		</button>
		<p class="muted">Starts the app again, as if you had closed and reopened it.</p>
	</div>
	<div aria-live="polite">
		{#if restarting}
			<p class="notice">Restarting Shortsmith… this page reloads by itself.</p>
		{:else if error}
			<p class="error-box">{error}</p>
		{/if}
	</div>
</section>

<style>
	li {
		overflow-wrap: anywhere;
	}
</style>
