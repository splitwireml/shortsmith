const roundSteps = [1, 2, 2.5, 5];

export function niceMax(value: number): number {
	if (!Number.isFinite(value) || value <= 0) return 1;
	const power = 10 ** Math.floor(Math.log10(value));
	return [1, 2, 2.5, 4, 5, 8, 10]
		.map((step) => step * power)
		.find((top) => top >= value && Number.isFinite(top)) ?? value;
}

export function ticks(max: number): number[] {
	if (!Number.isFinite(max) || max <= 0) return [0];
	const quarter = max / 4;
	const magnitude = quarter / 10 ** Math.floor(Math.log10(quarter));
	const segments = roundSteps.some((step) => Math.abs(step - magnitude) < 1e-10) ? 4 : 5;
	return Array.from({ length: segments + 1 }, (_, i) => (i / segments) * max);
}

export function xPositions(count: number, left: number, right: number): number[] {
	if (count === 1) return [(left + right) / 2];
	return Array.from({ length: count }, (_, i) => left + (i / (count - 1)) * (right - left));
}

export function yAt(value: number, max: number, top: number, bottom: number): number {
	if (!Number.isFinite(max) || max <= 0 || !Number.isFinite(value)) return bottom;
	return bottom - (Math.min(max, Math.max(0, value)) / max) * (bottom - top);
}
