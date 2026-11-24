import { describe, expect, it } from 'vitest';
import { assetState } from './assets';
import type { Asset } from './types';

// Fields as in docs/05-assets.md "Data". Only the keys matter to the rule;
// the rest is filler so the type holds.
function asset(overrides: Partial<Asset> = {}): Asset {
	return {
		id: 3,
		created_at: '2026-11-24T09:00:00Z',
		pipeline_id: 1,
		kind: 'character',
		name: 'Mira',
		role: 'narrator fox',
		description: 'Kind, curious, a little clumsy.',
		appearance_prompt: 'A small red fox in a green scarf',
		appearance_key: null,
		style_prompt: '',
		style_key: null,
		voice_prompt: '',
		voice_gender: '',
		voice_language: 'en-US',
		voice_id: null,
		voice_sample_key: null,
		active: true,
		...overrides
	};
}

// Storage keys exactly as the backend names them.
const REAL_LOOK = 'assets/3/appearance.png';
const PRACTICE_LOOK = 'assets/3/appearance-practice.png';

describe('assetState', () => {
	it('is not ready until the appearance is made, in either mode', () => {
		// Style and voice made, appearance not: still not ready.
		const mira = asset({
			style_key: 'assets/3/style.png',
			voice_id: 'voice_abc123',
			voice_sample_key: 'assets/3/voice.wav'
		});
		expect(assetState(mira, false)).toBe('not-ready');
		expect(assetState(mira, true)).toBe('not-ready');
	});

	it('is ready with a real appearance in either mode; style and voice are optional', () => {
		const mira = asset({ appearance_key: REAL_LOOK });
		expect(assetState(mira, false)).toBe('ready');
		expect(assetState(mira, true)).toBe('ready');
	});

	it('a practice appearance is practice-only in real mode but ready in practice mode', () => {
		const mira = asset({ appearance_key: PRACTICE_LOOK });
		expect(assetState(mira, false)).toBe('practice-only');
		expect(assetState(mira, true)).toBe('ready');
	});

	it('only the appearance decides: practice style and voice do not hold back a real one', () => {
		const mira = asset({
			appearance_key: REAL_LOOK,
			style_key: 'assets/3/style-practice.png',
			voice_id: 'practice-voice-3',
			voice_sample_key: 'assets/3/voice-practice.wav'
		});
		expect(assetState(mira, false)).toBe('ready');
	});

	it('settings follow the same rule through their look', () => {
		const library = (appearance_key: string | null) =>
			asset({ id: 5, kind: 'environment', name: 'Old library', role: '', appearance_key });
		expect(assetState(library(null), false)).toBe('not-ready');
		expect(assetState(library('assets/5/appearance-practice.png'), false)).toBe('practice-only');
		expect(assetState(library('assets/5/appearance.png'), false)).toBe('ready');
	});

	it('"Used in new videos" off does not change the state', () => {
		expect(assetState(asset({ appearance_key: REAL_LOOK, active: false }), false)).toBe('ready');
	});
});
