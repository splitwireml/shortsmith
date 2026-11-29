<script lang="ts">
	let {
		value, max, size = 'md', tone = 'ink', label
	}: {
		value: number;
		max: number;
		size?: 'sm' | 'md' | 'lg';
		tone?: 'ink' | 'accent';
		label: string;
	} = $props();

	const limit = $derived(Number.isFinite(max) && max > 0 ? max : 0);
	const filled = $derived(limit && Number.isFinite(value) ? Math.min(limit, Math.max(0, value)) : 0);
</script>

<span
	class={['meter', size, tone]}
	role="meter"
	aria-label={label}
	aria-valuemin={0}
	aria-valuemax={limit || 1}
	aria-valuenow={filled}
	style:--fill={limit ? `${(filled / limit) * 100}%` : '0%'}
><span></span></span>

<style>
	.meter { display: block; height: var(--meter-md); background: var(--track); border-radius: var(--radius-pill); }
	.meter span { display: block; width: var(--fill); height: 100%; background: var(--ink); border-radius: inherit; }
	.sm { height: var(--meter-sm); }
	.lg { height: var(--meter-lg); }
	.accent { background: var(--side-track); }
	.accent span { background: var(--accent); }
</style>
