import { describe, expect, it } from 'vitest';
import { SCREENS, composeCharacter, composeSetting, nextStep, type Picks } from './assetSteps';
import type { AssetKind } from './types';

// Contract: docs/07-asset-wizard.md, "Manager decisions > W1".
// Picks hold the chip labels tapped, or the words typed under "Something else…".

// Follows nextStep from `from` until 'done'; the cap stops a loop from hanging the run.
function walk(kind: AssetKind, picks: Picks, from = SCREENS[kind][0].id): string[] {
	const ids = [from];
	while (ids[ids.length - 1] !== 'done') {
		ids.push(nextStep(kind, ids[ids.length - 1], picks));
		if (ids.length > 30) throw new Error(`never reaches done: ${ids.join(' → ')}`);
	}
	return ids;
}

const CHARACTER_IDS = [
	'name-role',
	'traits',
	'what',
	'age',
	'looks',
	'appearance-picture',
	'outfit',
	'colours',
	'style-picture',
	'voice-gender',
	'voice-age',
	'voice-sound',
	'voice-pace',
	'voice-make',
	'done'
];
const SETTING_IDS = ['name-place', 'light', 'mood', 'look-picture', 'done'];

const FULL_CHARACTER: Picks = {
	'name-role': ['Narrator'],
	traits: ['Kind', 'Curious', 'Funny'],
	what: ['Animal'],
	age: ['Grown-up'],
	looks: ['Big eyes', 'Hat'],
	outfit: ['Sporty'],
	colours: ['Red', 'Blue'],
	'voice-gender': ['Female'],
	'voice-age': ['Adult'],
	'voice-sound': ['Warm', 'Bright'],
	'voice-pace': ['Lively']
};

const FULL_SETTING: Picks = {
	'name-place': ['City street'],
	light: ['Sunset'],
	mood: ['Cozy', 'Mysterious']
};

describe('composeCharacter', () => {
	it('turns a full set of picks and own words into the API fields', () => {
		expect(composeCharacter(FULL_CHARACTER, { traits: 'Loves old books.' })).toEqual({
			role: 'Narrator',
			description: 'Kind, curious and funny. Loves old books.',
			appearance_prompt: 'An animal who looks grown-up, with big eyes and a hat.',
			style_prompt: 'Sporty clothes in red and blue.',
			voice_prompt: 'A warm, bright adult female voice, lively pace.',
			voice_gender: 'female'
		});
	});

	it('uses "Something else" words as typed and leaves out the parts not picked', () => {
		const picks: Picks = {
			'name-role': ['Grumpy shopkeeper'],
			traits: ['Wise', 'shy around cats'],
			what: ['a red fox'],
			age: ['Child'],
			colours: ['Green'],
			'voice-gender': ['No preference'],
			'voice-age': ['Older']
		};
		expect(composeCharacter(picks)).toEqual({
			role: 'Grumpy shopkeeper',
			description: 'Wise and shy around cats.',
			appearance_prompt: 'A red fox who looks very young.',
			style_prompt: 'Clothes in green.',
			voice_prompt: 'An older voice.',
			voice_gender: ''
		});
	});

	it('builds a sentence from a single part', () => {
		expect(composeCharacter({ outfit: ['Uniform'] }).style_prompt).toBe('A uniform.');
		expect(composeCharacter({ 'voice-pace': ['Fast'] }).voice_prompt).toBe('A voice, fast pace.');
		expect(composeCharacter({}, { traits: 'Loves old books.' }).description).toBe(
			'Loves old books.'
		);
	});

	it('"No preference" on its own makes no voice words', () => {
		const out = composeCharacter({ 'voice-gender': ['No preference'] });
		expect(out.voice_prompt).toBe('');
		expect(out.voice_gender).toBe('');
	});
});

describe('composeSetting', () => {
	it('gives the same sentence for description and look', () => {
		const text = 'A city street at sunset. Cozy and mysterious. Smells of rain.';
		expect(composeSetting(FULL_SETTING, { mood: 'Smells of rain.' })).toEqual({
			description: text,
			appearance_prompt: text
		});
	});

	it('uses typed place and light, and "a place" when no place is picked', () => {
		const place = (picks: Picks) => composeSetting(picks).appearance_prompt;
		expect(place({ 'name-place': ['an old library'], light: ['Night'] })).toBe(
			'An old library at night.'
		);
		expect(place({ 'name-place': ['Beach'], light: ['golden hour'] })).toBe('A beach, golden hour.');
		expect(place({ light: ['Night'] })).toBe('A place at night.');
	});
});

describe('nothing picked', () => {
	it('gives empty strings, never "undefined" or a lone "."', () => {
		const blank: Picks = { traits: [], what: [], outfit: [], 'voice-gender': [], mood: [] };
		const noWords = { traits: '', mood: '' };
		for (const picks of [{}, blank]) {
			expect(composeCharacter(picks, noWords)).toEqual({
				role: '',
				description: '',
				appearance_prompt: '',
				style_prompt: '',
				voice_prompt: '',
				voice_gender: ''
			});
			expect(composeSetting(picks, noWords)).toEqual({ description: '', appearance_prompt: '' });
		}
	});
});

describe('steps', () => {
	it('a character walks every screen in order when everything is answered', () => {
		expect(SCREENS.character.map((s) => s.id)).toEqual(CHARACTER_IDS);
		expect(SCREENS.character.map((s) => s.step)).toEqual([
			1, 2, 3, 4, 5, 5, 6, 6, 6, 7, 7, 7, 7, 7, 8
		]);
		expect(walk('character', FULL_CHARACTER)).toEqual(CHARACTER_IDS);
		expect(nextStep('character', 'done', FULL_CHARACTER)).toBe('done');
	});

	it('a setting walks its five screens whatever is picked', () => {
		expect(SCREENS.environment.map((s) => s.id)).toEqual(SETTING_IDS);
		expect(SCREENS.environment.map((s) => s.step)).toEqual([1, 2, 3, 4, 5]);
		expect(walk('environment', FULL_SETTING)).toEqual(SETTING_IDS);
		expect(walk('environment', {})).toEqual(SETTING_IDS);
		expect(nextStep('environment', 'done', {})).toBe('done');
	});

	it('no outfit skips outfit and style; no voice gender skips the voice', () => {
		const start = ['name-role', 'traits', 'what', 'age', 'looks', 'appearance-picture'];
		expect(walk('character', {})).toEqual([...start, 'outfit', 'voice-gender', 'done']);

		const noOutfit = { ...FULL_CHARACTER, outfit: [], colours: [] };
		expect(walk('character', noOutfit)).toEqual([
			...start,
			'outfit',
			'voice-gender',
			'voice-age',
			'voice-sound',
			'voice-pace',
			'voice-make',
			'done'
		]);
	});

	it('the voice has four quick picks under step 7, and "No preference" does not skip them', () => {
		const subs = SCREENS.character
			.filter((s) => s.sub !== undefined)
			.map((s) => [s.id, s.step, s.sub]);
		expect(subs).toEqual([
			['voice-gender', 7, 1],
			['voice-age', 7, 2],
			['voice-sound', 7, 3],
			['voice-pace', 7, 4]
		]);
		const voice = ['voice-gender', 'voice-age', 'voice-sound', 'voice-pace', 'voice-make', 'done'];
		// Only the gender decides; the later quick picks may be left empty.
		expect(walk('character', { 'voice-gender': ['No preference'] }, 'voice-gender')).toEqual(voice);
		expect(walk('character', { 'voice-gender': ['Male'] }, 'voice-gender')).toEqual(voice);
	});

	it('the picture step cannot be skipped, even with nothing picked before it', () => {
		const optional = (kind: AssetKind) =>
			SCREENS[kind].filter((s) => s.optional).map((s) => s.id);
		expect(optional('character')).toEqual([
			'outfit',
			'colours',
			'style-picture',
			'voice-gender',
			'voice-make'
		]);
		expect(optional('environment')).toEqual([]);
		expect(nextStep('character', 'looks', {})).toBe('appearance-picture');
		expect(nextStep('environment', 'mood', {})).toBe('look-picture');
	});
});
