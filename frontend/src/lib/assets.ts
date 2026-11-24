// Plain rules for characters and settings, kept pure so they can be
// tested without a browser. The word for these in the code is Asset;
// the person using the app only ever reads “character” and “setting”.

import type { Asset, AssetInput } from './types';

export type AssetState = 'not-ready' | 'practice-only' | 'ready';

// Ready means the main picture has been made. A picture made in
// practice mode counts only while practice mode is still on — real
// videos never use practice pictures (or practice voices).
export function assetState(
	asset: Pick<Asset, 'appearance_key'>,
	practiceMode: boolean
): AssetState {
	if (!asset.appearance_key) return 'not-ready';
	if (isPracticeKey(asset.appearance_key) && !practiceMode) return 'practice-only';
	return 'ready';
}

export function isPracticeKey(key: string | null | undefined): boolean {
	return key !== null && key !== undefined && key.includes('-practice');
}

export function isPracticeVoice(voiceId: string | null | undefined): boolean {
	return voiceId !== null && voiceId !== undefined && voiceId.startsWith('practice-');
}

// The state line shown on the editor page, in the person's words.
export function assetStateLine(
	asset: Pick<Asset, 'appearance_key' | 'kind'>,
	practiceMode: boolean
): string {
	const state = assetState(asset, practiceMode);
	if (state === 'ready') return 'Ready';
	if (state === 'practice-only') {
		return 'Practice picture — make it again with practice mode off to use it in real videos';
	}
	return asset.kind === 'environment'
		? 'Not ready — make the look first'
		: 'Not ready — make the appearance first';
}

export function inputFromAsset(asset: Asset): AssetInput {
	return {
		kind: asset.kind,
		name: asset.name,
		role: asset.role,
		description: asset.description,
		appearance_prompt: asset.appearance_prompt,
		style_prompt: asset.style_prompt,
		voice_prompt: asset.voice_prompt,
		voice_gender: asset.voice_gender,
		voice_language: asset.voice_language,
		active: asset.active
	};
}

export const VOICE_LANGUAGES: { code: string; label: string }[] = [
	{ code: 'en-US', label: 'English (US)' },
	{ code: 'en-GB', label: 'English (UK)' },
	{ code: 'en-AU', label: 'English (Australia)' },
	{ code: 'en-IN', label: 'English (India)' },
	{ code: 'es-ES', label: 'Spanish' },
	{ code: 'fr-FR', label: 'French' },
	{ code: 'de-DE', label: 'German' },
	{ code: 'hi-IN', label: 'Hindi' },
	{ code: 'pt-BR', label: 'Portuguese' }
];
