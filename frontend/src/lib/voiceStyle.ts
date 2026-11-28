// Who speaks in a recipe's videos (docs/09-who-speaks.md): the form's
// defaults and the words the video page shows. Plain data so the rules
// can be tested.

import type { Asset, PipelineInput, SpokenLine, VideoPlan } from './types';

type VoiceFields = Pick<PipelineInput, 'voice_style' | 'narrator_name' | 'narrator_voice_prompt'>;
// The same fields as an answer may carry them: missing or null.
type MaybeVoiceFields = { [K in keyof VoiceFields]?: VoiceFields[K] | null };
type PlanScene = NonNullable<VideoPlan['scenes']>[number];

// The server's defaults (models.PipelineBase), in one place for the browser.
export const VOICE_DEFAULTS: VoiceFields = {
	voice_style: 'legacy',
	narrator_name: 'Nova',
	narrator_voice_prompt: 'a warm, clear female voice, friendly and calm, at a steady pace'
};

// An app not restarted since these fields were added answers without them,
// so each missing one is filled in; anything given, even blank, is kept.
export function withVoiceStyle<T extends object>(
	input: T & MaybeVoiceFields
): Omit<T, keyof VoiceFields> & VoiceFields {
	return {
		...input,
		voice_style: input.voice_style ?? VOICE_DEFAULTS.voice_style,
		narrator_name: input.narrator_name ?? VOICE_DEFAULTS.narrator_name,
		narrator_voice_prompt: input.narrator_voice_prompt ?? VOICE_DEFAULTS.narrator_voice_prompt
	};
}

// The same rendering the clip and the quality check get (clip_audio.said_line).
export function saidLine(line: SpokenLine): string {
	const how = (line.how ?? '').trim();
	return `${line.speaker ?? ''} says${how ? ` ${how}` : ''}: “${line.text ?? ''}”`;
}

function characterFor(id: number | null | undefined, assets: Asset[]): Asset | undefined {
	return assets.find((entry) => entry.id === id && entry.kind === 'character');
}

// One entry per cast member, with the voice words the clip is told: a
// character's own voice words win over the planner's guess.
export function castList(
	plan: VideoPlan,
	assets: Asset[]
): { name: string; voice: string; look: string; yours: boolean }[] {
	return (plan.cast ?? []).map((member) => {
		const character = characterFor(member.asset_id, assets);
		const ownVoice = character?.voice_prompt.trim() ?? '';
		return {
			name: member.name ?? '',
			voice: ownVoice || (member.voice ?? ''),
			// A character of yours is drawn from their picture, not from words.
			look: character ? '' : (member.look ?? ''),
			yours: character !== undefined
		};
	});
}

// A character who speaks is named as before. The plan's narrator is named
// only while voices come from Google: otherwise the Settings narrator
// voice speaks, and the label would name someone who is not speaking.
export function narratedBy(
	scene: PlanScene,
	plan: VideoPlan,
	assets: Asset[],
	voicesFromGoogle: boolean
): string {
	const speaker = assets.find((entry) => entry.id === scene.speaker_id);
	if (speaker?.name) return speaker.name;
	const narrator = plan.narrator?.name?.trim() ?? '';
	return scene.narration && narrator && voicesFromGoogle ? narrator : '';
}
