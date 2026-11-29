<script lang="ts">
	import { api } from '$lib/api';
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';
	import SettingRow from './ui/SettingRow.svelte';
	import Switch from './ui/Switch.svelte';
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

<section class="card" id="app-updates">
	<h2>Shortsmith itself</h2>
	{#if info?.version || info?.checked_at}
		<p class="muted small">
			{#if info.version}
				You have version {info.version}{info.version_date ? ` from ${date.format(new Date(info.version_date))}` : ''}.
			{/if}
			{#if info.checked_at}Last checked {time.format(new Date(info.checked_at))}.{/if}
		</p>
	{/if}
	{#if info?.problem}<p class="muted small">{info.problem}</p>{/if}
	{#if info?.can_update !== false || (info?.behind ?? 0) > 0}
		<div class="update-box row-between">
			{#if info && info.behind > 0}
				<div>
					<strong>{info.behind} {info.behind === 1 ? 'change is' : 'changes are'} waiting</strong>
					<ul class="muted small">
						{#each info.changes as subject, index (`${index}-${subject}`)}<li>{subject}</li>{/each}
					</ul>
				</div>
			{/if}
			<div class="row">
				{#if info?.can_update !== false}
					<Button disabled={working || restarting} onclick={checkNow}>Check now</Button>
				{/if}
				{#if info && info.behind > 0 && !info.problem}
					<Button variant="primary" disabled={working || restarting} onclick={() => restart('/updates/apply')}>
						Update and restart
					</Button>
				{/if}
			</div>
		</div>
	{/if}
	<SettingRow label="Update by itself when nothing is being made" inputId="input-auto-update"
		hint="Shortsmith checks every hour and installs updates when no video is being made or uploaded. It goes back to the version before if the update does not start. Copies downloaded as a ZIP can't update themselves.">
		<div class="row small">
			<Switch id="input-auto-update" label="Update by itself when nothing is being made"
				checked={autoUpdate === true} disabled={working || restarting || autoUpdate === null || !info || info.can_update === false}
				onchange={saveAutoUpdate} />
			<span>{autoUpdate === null ? 'Not yet known' : autoUpdate ? 'On' : 'Off'}</span>
		</div>
	</SettingRow>
	<SettingRow label="Restart Shortsmith" hint="Starts the app again, as if you had closed and reopened it.">
		<Button disabled={working || restarting || !info} onclick={() => restart('/restart')}>Restart</Button>
	</SettingRow>
	{#if restarting}<Notice>Restarting Shortsmith… this page reloads by itself.</Notice>
	{:else if error}<Notice tone="error">{error}</Notice>{/if}
</section>

<style>
	section { padding: 22px 24px; }
	.update-box { align-items: center; margin-bottom: 8px; padding: 16px; background: var(--bg); border-radius: var(--radius-tile); }
	ul { margin: 0; padding-left: 16px; overflow-wrap: anywhere; }
	@media (width < 860px) { section { padding: 16px; } }
</style>
