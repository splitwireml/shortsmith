// The step-by-step maker as plain data and pure functions.
// Contract: docs/07-asset-wizard.md, "Manager decisions > W1".
import type { AssetInput, AssetKind } from './types';

export type Picks = Record<string, string[]>;
export type Words = Record<string, string>;

export interface Screen {
	id: string;
	step: number;
	sub?: number;
	question: string;
	pick?: 'one' | number;
	options?: string[];
	make?: 'appearance' | 'style' | 'voice';
	optional: boolean;
	feeds: (keyof AssetInput)[];
}

// Each option list is written once, here, and used by both the
// screens below and the sentence functions further down.
const ROLE_OPTIONS = ['Narrator', 'Hero', 'Sidekick', 'Expert', 'Villain', 'Comic relief', 'Mascot'];
const TRAIT_OPTIONS = ['Kind', 'Curious', 'Brave', 'Funny', 'Calm', 'Energetic', 'Grumpy', 'Wise'];
const WHAT_OPTIONS = ['Person', 'Animal', 'Robot', 'Creature'];
const AGE_OPTIONS = ['Child', 'Teen', 'Young adult', 'Grown-up', 'Older'];
const LOOK_OPTIONS = ['Short hair', 'Long hair', 'Curly hair', 'Glasses', 'Freckles', 'Beard', 'Hat', 'Big eyes'];
const OUTFIT_OPTIONS = ['Casual', 'Smart', 'Sporty', 'Uniform', 'Fantasy', 'Futuristic', 'Traditional'];
const COLOUR_OPTIONS = ['Red', 'Orange', 'Yellow', 'Green', 'Blue', 'Purple', 'Black', 'White'];
const VOICE_GENDER_OPTIONS = ['Female', 'Male', 'No preference'];
const VOICE_AGE_OPTIONS = ['Young', 'Adult', 'Older'];
const VOICE_SOUND_OPTIONS = ['Warm', 'Bright', 'Deep', 'Soft', 'Raspy', 'Crisp'];
const VOICE_PACE_OPTIONS = ['Calm', 'Lively', 'Fast'];
const PLACE_OPTIONS = ['Indoors', 'City street', 'Nature', 'Beach', 'Fantasy world', 'Space', 'Underwater'];
const LIGHT_OPTIONS = ['Dawn', 'Daytime', 'Sunset', 'Night'];
const MOOD_OPTIONS = ['Cozy', 'Peaceful', 'Busy', 'Mysterious', 'Eerie', 'Bright and cheerful', 'Rainy', 'Snowy'];

export const SCREENS: Record<AssetKind, Screen[]> = {
	character: [
		{ id: 'name-role', step: 1, question: 'Who is this character?',
			pick: 'one', options: ROLE_OPTIONS, optional: false, feeds: ['name', 'role'] },
		{ id: 'traits', step: 2, question: 'What are they like?',
			pick: 3, options: TRAIT_OPTIONS, optional: false, feeds: ['description'] },
		{ id: 'what', step: 3, question: 'What are they?',
			pick: 'one', options: WHAT_OPTIONS, optional: false, feeds: ['appearance_prompt'] },
		{ id: 'age', step: 4, question: 'How old do they look?',
			pick: 'one', options: AGE_OPTIONS, optional: false, feeds: ['appearance_prompt'] },
		{ id: 'looks', step: 5, question: 'How would we recognise them?',
			pick: 3, options: LOOK_OPTIONS, optional: false, feeds: ['appearance_prompt'] },
		{ id: 'appearance-picture', step: 5, question: 'Make the picture',
			make: 'appearance', optional: false, feeds: ['appearance_prompt'] },
		{ id: 'outfit', step: 6, question: 'What do they wear?',
			pick: 'one', options: OUTFIT_OPTIONS, optional: true, feeds: ['style_prompt'] },
		{ id: 'colours', step: 6, question: 'Which colours?',
			pick: 2, options: COLOUR_OPTIONS, optional: true, feeds: ['style_prompt'] },
		{ id: 'style-picture', step: 6, question: 'Make the style picture',
			make: 'style', optional: true, feeds: ['style_prompt'] },
		{ id: 'voice-gender', step: 7, sub: 1, question: 'A female or male voice?',
			pick: 'one', options: VOICE_GENDER_OPTIONS, optional: true, feeds: ['voice_prompt', 'voice_gender'] },
		{ id: 'voice-age', step: 7, sub: 2, question: 'How old do they sound?',
			pick: 'one', options: VOICE_AGE_OPTIONS, optional: false, feeds: ['voice_prompt'] },
		{ id: 'voice-sound', step: 7, sub: 3, question: 'How do they sound?',
			pick: 2, options: VOICE_SOUND_OPTIONS, optional: false, feeds: ['voice_prompt'] },
		{ id: 'voice-pace', step: 7, sub: 4, question: 'How fast do they speak?',
			pick: 'one', options: VOICE_PACE_OPTIONS, optional: false, feeds: ['voice_prompt'] },
		{ id: 'voice-make', step: 7, question: 'Make the voice',
			make: 'voice', optional: true, feeds: ['voice_prompt', 'voice_language'] },
		{ id: 'done', step: 8, question: 'All done', optional: false, feeds: [] }
	],
	environment: [
		{ id: 'name-place', step: 1, question: 'What is this place?',
			pick: 'one', options: PLACE_OPTIONS, optional: false, feeds: ['name', 'description', 'appearance_prompt'] },
		{ id: 'light', step: 2, question: 'When is it?',
			pick: 'one', options: LIGHT_OPTIONS, optional: false, feeds: ['description', 'appearance_prompt'] },
		{ id: 'mood', step: 3, question: 'What does it feel like?',
			pick: 2, options: MOOD_OPTIONS, optional: false, feeds: ['description', 'appearance_prompt'] },
		{ id: 'look-picture', step: 4, question: 'Make the picture of this place',
			make: 'appearance', optional: false, feeds: ['description', 'appearance_prompt'] },
		{ id: 'done', step: 5, question: 'All done', optional: false, feeds: [] }
	]
};

function picksFor(picks: Picks, id: string): string[] {
	return (picks[id] ?? []).map((v) => v.trim()).filter(Boolean);
}
function firstPick(picks: Picks, id: string): string {
	return picksFor(picks, id)[0] ?? '';
}
function ownWords(words: Words | undefined, id: string): string {
	return (words?.[id] ?? '').trim();
}
function capitalise(text: string): string {
	return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}
// "a, b and c"
function joinList(items: string[]): string {
	if (items.length <= 1) return items[0] ?? '';
	if (items.length === 2) return `${items[0]} and ${items[1]}`;
	return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}
// Known chip -> its phrase (or lower-cased label); typed words stay as typed.
function phrase(value: string, map: Record<string, string>, known: string[]): string {
	if (value in map) return map[value];
	if (known.includes(value)) return value.toLowerCase();
	return value;
}
function phrases(values: string[], map: Record<string, string>, known: string[]): string[] {
	return values.map((v) => phrase(v, map, known));
}

const WHAT_MAP: Record<string, string> = {
	Person: 'a person', Animal: 'an animal', Robot: 'a robot', Creature: 'a creature'
};
const AGE_MAP: Record<string, string> = {
	Child: 'very young', Teen: 'teenage', 'Young adult': 'young', 'Grown-up': 'grown-up', Older: 'older'
};
const LOOKS_MAP: Record<string, string> = { Beard: 'a beard', Hat: 'a hat' };
const PLACE_MAP: Record<string, string> = {
	Indoors: 'indoors', 'City street': 'a city street', Nature: 'out in nature', Beach: 'a beach',
	'Fantasy world': 'a fantasy world', Space: 'outer space', Underwater: 'underwater'
};
const LIGHT_MAP: Record<string, string> = {
	Dawn: 'at dawn', Daytime: 'in daylight', Sunset: 'at sunset', Night: 'at night'
};

export function composeCharacter(picks: Picks, words?: Words): {
	role: string; description: string; appearance_prompt: string;
	style_prompt: string; voice_prompt: string; voice_gender: string;
} {
	const rolePick = firstPick(picks, 'name-role');
	const role = rolePick ? capitalise(rolePick) : '';

	const traitList = phrases(picksFor(picks, 'traits'), {}, TRAIT_OPTIONS);
	const traitsOwn = ownWords(words, 'traits');
	let description = '';
	if (traitList.length) description = `${capitalise(joinList(traitList))}.`;
	if (traitsOwn) description = description ? `${description} ${traitsOwn}` : traitsOwn;

	const what = firstPick(picks, 'what');
	const age = firstPick(picks, 'age');
	const looksList = phrases(picksFor(picks, 'looks'), LOOKS_MAP, LOOK_OPTIONS);
	let appearance_prompt = '';
	if (what || age || looksList.length) {
		let text = what ? phrase(what, WHAT_MAP, []) : 'someone';
		if (age) text += ` who looks ${phrase(age, AGE_MAP, [])}`;
		if (looksList.length) text += `, with ${joinList(looksList)}`;
		appearance_prompt = `${capitalise(text)}.`;
	}

	const outfit = firstPick(picks, 'outfit');
	const colourList = phrases(picksFor(picks, 'colours'), {}, COLOUR_OPTIONS);
	let style_prompt = '';
	if (outfit || colourList.length) {
		let outfitPhrase = 'clothes';
		if (outfit === 'Uniform') outfitPhrase = 'a uniform';
		else if (OUTFIT_OPTIONS.includes(outfit)) outfitPhrase = `${outfit.toLowerCase()} clothes`;
		else if (outfit) outfitPhrase = outfit;
		let text = outfitPhrase;
		if (colourList.length) text += ` in ${joinList(colourList)}`;
		style_prompt = `${capitalise(text)}.`;
	}

	const genderPick = firstPick(picks, 'voice-gender');
	const voice_gender = genderPick === 'Female' ? 'female' : genderPick === 'Male' ? 'male' : '';
	const genderWord = voice_gender;
	const voiceAge = firstPick(picks, 'voice-age');
	const ageWord = voiceAge ? phrase(voiceAge, {}, VOICE_AGE_OPTIONS) : '';
	const soundList = phrases(picksFor(picks, 'voice-sound'), {}, VOICE_SOUND_OPTIONS);
	const soundsJoined = soundList.join(', ');
	const pacePick = firstPick(picks, 'voice-pace');
	const paceWord = pacePick ? phrase(pacePick, {}, VOICE_PACE_OPTIONS) : '';
	let voice_prompt = '';
	if (soundsJoined || ageWord || genderWord || paceWord) {
		const modifiers = [soundsJoined, ageWord, genderWord].filter(Boolean).join(' ');
		const nounPhrase = modifiers ? `${modifiers} voice` : 'voice';
		const article = /^[aeiou]/i.test(nounPhrase) ? 'An' : 'A';
		voice_prompt = `${article} ${nounPhrase}${paceWord ? `, ${paceWord} pace` : ''}.`;
	}

	return { role, description, appearance_prompt, style_prompt, voice_prompt, voice_gender };
}

export function composeSetting(picks: Picks, words?: Words): {
	description: string; appearance_prompt: string;
} {
	const place = firstPick(picks, 'name-place');
	const light = firstPick(picks, 'light');
	const moodList = phrases(picksFor(picks, 'mood'), {}, MOOD_OPTIONS);
	const moodOwn = ownWords(words, 'mood');
	if (!place && !light && !moodList.length && !moodOwn) {
		return { description: '', appearance_prompt: '' };
	}
	let first = place ? phrase(place, PLACE_MAP, []) : 'a place';
	if (light) {
		first += light in LIGHT_MAP ? ` ${LIGHT_MAP[light]}` : `, ${light}`;
	}
	const sentences = [`${capitalise(first)}.`];
	if (moodList.length) sentences.push(`${capitalise(joinList(moodList))}.`);
	if (moodOwn) sentences.push(moodOwn);
	const text = sentences.join(' ');
	return { description: text, appearance_prompt: text };
}

// The parts a finished card's Change buttons walk through.
export const CHANGE_PARTS: Record<AssetKind, Record<string, string[]>> = {
	character: {
		who: ['name-role', 'traits'],
		picture: ['what', 'age', 'looks', 'appearance-picture'],
		outfit: ['outfit', 'colours', 'style-picture'],
		voice: ['voice-gender', 'voice-age', 'voice-sound', 'voice-pace', 'voice-make']
	},
	environment: { place: ['name-place', 'light', 'mood', 'look-picture'] }
};

export function nextStep(kind: AssetKind, current: string, picks: Picks): string {
	if (current === 'done') return 'done';
	const screens = SCREENS[kind];
	const index = screens.findIndex((s) => s.id === current);
	if (index < 0) return 'done';
	if (kind === 'character' && current === 'outfit' && !picksFor(picks, 'outfit').length) {
		return 'voice-gender';
	}
	if (kind === 'character' && current === 'voice-gender' && !picksFor(picks, 'voice-gender').length) {
		return 'done';
	}
	return screens[index + 1]?.id ?? 'done';
}
