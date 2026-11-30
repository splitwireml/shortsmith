import { describe, expect, it } from 'vitest';
import { lookPriceText, lookSpendText } from './looks';

// The contract for lib/looks.ts (docs/16-look-pictures.md, manager decision 10).
//   LookPrice = { usd: number | null; model: string; name: string; practice: boolean }
//     (GET /api/looks/price)
//   lookPriceText(price: LookPrice): string
//     The price line under a Make button. Practice wins over everything.
//   lookSpendText(count: number, usd: number): string
//     The running total below the cards; "" hides the line when nothing was made.

const PRICED = { usd: 0.039, model: 'gemini-3.1-flash-image', name: 'Nano Banana 2.1', practice: false };

describe('lookPriceText', () => {
	it('gives the price of one picture in the app money format', () => {
		expect(lookPriceText(PRICED)).toBe('about $0.04 a picture');
	});

	it('names the model when its price is not known', () => {
		expect(lookPriceText({ ...PRICED, usd: null, model: 'acme/painter-9', name: 'Painter 9' })).toBe(
			'Price not known for Painter 9'
		);
	});

	it.each([0.039, null])('says it is free in practice mode (price %s)', (usd) => {
		expect(lookPriceText({ ...PRICED, usd, practice: true })).toBe('Free in practice mode');
	});
});

describe('lookSpendText', () => {
	it('hides the line before any picture is made', () => {
		expect(lookSpendText(0, 0)).toBe('');
	});

	it('says "1 picture" for one', () => {
		expect(lookSpendText(1, 0.039)).toBe('Made here so far: 1 picture, $0.04');
	});

	it('says "pictures" for more than one', () => {
		expect(lookSpendText(3, 0.1)).toBe('Made here so far: 3 pictures, $0.10');
	});

	it('still shows practice pictures, which cost nothing', () => {
		expect(lookSpendText(2, 0)).toBe('Made here so far: 2 pictures, $0.00');
	});
});
