<script lang="ts">
	import { icons, type IconName } from '$lib/icons';

	let { name, size = 18, weight = 1.8 }: { name: IconName; size?: number; weight?: number } = $props();
</script>

<svg
	width={size}
	height={size}
	viewBox="0 0 24 24"
	fill={name === 'play' ? 'currentColor' : 'none'}
	stroke={name === 'play' ? 'none' : 'currentColor'}
	stroke-width={weight}
	stroke-linecap="round"
	stroke-linejoin="round"
	aria-hidden="true"
>
	<!-- These paths are fixed strings from icons.ts. -->
	{@html icons[name]}
</svg>
