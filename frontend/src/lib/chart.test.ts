import { describe, expect, it } from 'vitest';
import { niceMax, ticks, xPositions, yAt } from './chart';

// The contract for lib/chart.ts. Pixel arguments are SVG user units.
//   niceMax(value: number): number
//     Top of the value axis: a round number at or above `value`. Zero, a
//     negative number or no data at all (Math.max() of nothing is -Infinity) give 1.
//   ticks(max: number): number[]
//     Evenly spaced axis values, 0 first, `max` last. The step is max/4 when that
//     is round (1, 2, 2.5 or 5 times a power of ten), otherwise max/5.
//   xPositions(count: number, left: number, right: number): number[]
//     x of each point, the first at `left` and the last at `right`; a single
//     point sits in the middle. The column chart passes the centres of its first
//     and last column as `left` and `right`.
//   yAt(value: number, max: number, top: number, bottom: number): number
//     y of a value: 0 on the baseline (`bottom`), `max` at `top`.

// Pixel maths gives 111.19999… for 111.2; the chart cannot show the difference.
function expectClose(actual: number[], expected: number[]) {
	expect(actual).toHaveLength(expected.length);
	actual.forEach((x, i) => expect(x).toBeCloseTo(expected[i], 6));
}

describe('niceMax', () => {
	it('rounds the largest value up to a round axis top', () => {
		expect(niceMax(2310)).toBe(2500);
		expect(niceMax(7.93)).toBe(8);
		expect(niceMax(0)).toBe(1);
	});

	it('never cuts off the largest value', () => {
		for (const value of [0.42, 3, 99, 1001, 48_700]) {
			expect(niceMax(value)).toBeGreaterThanOrEqual(value);
		}
	});
});

describe('ticks', () => {
	it('steps by a quarter of the axis top when that is a round number', () => {
		expect(ticks(8)).toEqual([0, 2, 4, 6, 8]);
		expect(ticks(1)).toEqual([0, 0.25, 0.5, 0.75, 1]);
	});

	it('steps by a fifth when a quarter is not round', () => {
		expect(ticks(2500)).toEqual([0, 500, 1000, 1500, 2000, 2500]);
	});
});

describe('xPositions', () => {
	// The viewer-numbers chart in the mockup runs from x=44 to x=380.
	it('puts a single point in the middle', () => {
		expectClose(xPositions(1, 44, 380), [212]);
	});

	it('puts two points at the two edges', () => {
		expectClose(xPositions(2, 44, 380), [44, 380]);
	});

	it('spreads six points evenly from edge to edge', () => {
		expectClose(xPositions(6, 44, 380), [44, 111.2, 178.4, 245.6, 312.8, 380]);
	});
});

describe('yAt', () => {
	// The Analytics chart in the mockup: plot from y=20 (top) to y=250 (baseline).
	it('puts 0 on the baseline, the maximum at the top, and scales in between', () => {
		expect(yAt(0, 2500, 20, 250)).toBe(250);
		expect(yAt(2500, 2500, 20, 250)).toBe(20);
		expect(yAt(1250, 2500, 20, 250)).toBeCloseTo(135, 6);
	});
});

describe('no data', () => {
	it('draws an empty chart without NaN', () => {
		const max = niceMax(Math.max(...([] as number[])));
		expect(max).toBe(1);
		for (const tick of ticks(max)) expect(Number.isFinite(tick)).toBe(true);
		expect(xPositions(0, 44, 380)).toEqual([]);
		// A zero maximum must not divide by zero: everything sits on the baseline.
		expect(yAt(0, 0, 20, 250)).toBe(250);
	});
});
