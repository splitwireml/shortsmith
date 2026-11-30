import { LOOK_DEFAULTS } from './looks';
import type { Pipeline, PipelineInput } from './types';
import { VOICE_DEFAULTS, withVoiceStyle } from './voiceStyle';

export type RecipeStep = 'start' | 'idea' | 'look' | 'length' | 'schedule';
export type RecipeMode = 'new' | 'edit';

const STEPS: { id: RecipeStep; label: string }[] = [
	{ id: 'start', label: 'Start' },
	{ id: 'idea', label: 'The idea' },
	{ id: 'look', label: 'Look and sound' },
	{ id: 'length', label: 'Length and quality' },
	{ id: 'schedule', label: 'Schedule and publishing' }
];

const FIELDS: Record<RecipeStep, string[]> = {
	start: ['presets', 'describe'],
	idea: ['name', 'niche', 'objective', 'audience', 'region-notes'],
	look: ['genre', 'art-style', 'voice-style', 'narrator-name', 'narrator-voice'],
	length: ['target-seconds', 'video-resolution', 'keyframes', 'clip-seconds', 'clip-buffer'],
	schedule: ['every-days', 'videos-per-run', 'approval-mode', 'auto-approve-score', 'visibility', 'extra-notes']
};

export function recipeSteps(mode: RecipeMode) {
	return mode === 'edit' ? STEPS.slice(1) : STEPS;
}

export function stepForField(fieldId: string): RecipeStep | null {
	return STEPS.find(({ id }) => FIELDS[id].some((field) => fieldId === `field-${field}`))?.id ?? null;
}

type Check = [valid: boolean, field: string, message: string];

function pricedChecks(form: PipelineInput): Check[] {
	return [
		[wholeIn(form.target_seconds, 15, 60), 'target-seconds', 'Use a whole number from 15 to 60 seconds for the video length.'],
		[wholeIn(form.clip_seconds, 3, 15), 'clip-seconds', 'Use a whole number from 3 to 15 seconds for the clip length.'],
		[wholeIn(form.clip_buffer_pct, 0, 20), 'clip-buffer', 'Use a whole number from 0 to 20 percent for the clip length leeway.'],
		[wholeIn(form.every_days, 1), 'every-days', 'Enter a whole number of days, at least 1.'],
		[wholeIn(form.videos_per_run, 1), 'videos-per-run', 'Enter a whole number of videos, at least 1.']
	];
}

export function firstInvalidStep(form: PipelineInput): { step: RecipeStep; field: string; message: string } | null {
	const checks: Check[] = [
		[!!form.name.trim(), 'name', 'Give your recipe a name.'],
		[!!form.niche.trim(), 'niche', 'Say what the videos are about.'],
		[!!form.objective.trim(), 'objective', 'Say what the videos should achieve.'],
		[!!form.audience.trim(), 'audience', 'Say who the videos are for.'],
		[!!form.genre.trim(), 'genre', 'Describe the kind of video and its tone.'],
		[!!form.art_style.trim(), 'art-style', 'Describe how the videos should look.'],
		[form.voice_style !== 'narrator' || !!form.narrator_name.trim(), 'narrator-name', 'Give the narrator a name.'],
		...pricedChecks(form),
		[form.approval_mode !== 'auto' || wholeIn(form.auto_approve_score, 1, 10), 'auto-approve-score', 'Use a whole number from 1 to 10 for the approval score.']
	];
	const invalid = checks.find(([valid]) => !valid);
	if (!invalid) return null;
	const field = `field-${invalid[1]}`;
	const step = stepForField(field);
	return step ? { step, field, message: invalid[2] } : null;
}

function wholeIn(value: number, min: number, max = Infinity): boolean {
	return Number.isInteger(value) && value >= min && value <= max;
}

export function canPriceRecipe(form: PipelineInput) {
	return pricedChecks(form).every(([valid]) => valid);
}

export function stepSummaries(form: PipelineInput, presetName?: string): Record<RecipeStep, string> {
	const voice = form.voice_style === 'narrator'
		? `narrator ${form.narrator_name}` : form.voice_style === 'characters' ? 'characters speak' : '';
	return {
		start: presetName === 'Blank' ? 'From scratch' : presetName ? `From ${presetName}` : 'Preset or your idea',
		idea: form.niche || 'What the videos are about',
		look: [form.genre, voice].filter(Boolean).join(', ') || 'Style and who speaks',
		length: Number.isFinite(form.target_seconds) ? `${form.target_seconds} seconds, ${form.video_resolution}` : form.video_resolution,
		schedule: Number.isFinite(form.every_days) ? `Every ${form.every_days} ${form.every_days === 1 ? 'day' : 'days'}, ${form.visibility}` : form.visibility
	};
}

export function recipePace({ videos_per_run: count, every_days: days }: PipelineInput): string {
	return `${count} ${count === 1 ? 'video' : 'videos'} every ${days} ${days === 1 ? 'day' : 'days'}`;
}

export function recipeApproval(recipe: PipelineInput): string {
	return recipe.approval_mode === 'manual' ? 'You approve each one'
		: `Publishes on its own at ${recipe.auto_approve_score} out of 10`;
}

export function recipeState(recipe: Pipeline): string {
	return recipe.active ? 'Running on schedule' : recipe.last_run_at ? 'Paused' : 'Schedule not started';
}

export function blankRecipe(): PipelineInput {
	return {
		name: '', niche: '', objective: '', audience: '', region_notes: '', genre: '', art_style: '',
		target_seconds: 30, every_days: 2, videos_per_run: 1, approval_mode: 'manual', auto_approve_score: 8,
		visibility: 'private', extra_notes: '', video_resolution: '1080p', clip_seconds: 10,
		clip_buffer_pct: 10, keyframes: true, ...VOICE_DEFAULTS, ...LOOK_DEFAULTS
	};
}

export function withSmoothScenes(input: PipelineInput): PipelineInput {
	return { ...input, keyframes: input.keyframes ?? true };
}

export function recipeInput(source: Pipeline): PipelineInput {
	const { name, niche, objective, audience, region_notes, genre, art_style, target_seconds, every_days,
		videos_per_run, approval_mode, auto_approve_score, visibility, extra_notes, video_resolution,
		clip_seconds, clip_buffer_pct, keyframes, voice_style, narrator_name, narrator_voice_prompt,
		match_look, look_setting_words, look_cast_words, look_setting_key, look_cast_key } = source;
	return withVoiceStyle(withSmoothScenes({
		name, niche, objective, audience, region_notes, genre, art_style, target_seconds, every_days,
		videos_per_run, approval_mode, auto_approve_score, visibility, extra_notes, video_resolution,
		clip_seconds, clip_buffer_pct, keyframes, voice_style, narrator_name, narrator_voice_prompt,
		match_look, look_setting_words, look_cast_words, look_setting_key, look_cast_key
	}));
}

export function recipeForSave(form: PipelineInput): PipelineInput {
	// The server still requires a valid score when the approval control is hidden.
	if (form.approval_mode === 'manual' && !wholeIn(form.auto_approve_score, 1, 10)) {
		return { ...form, auto_approve_score: blankRecipe().auto_approve_score };
	}
	return form;
}

export function recipeFacts(recipe: PipelineInput) {
	const visibility = { private: 'Private', unlisted: 'Unlisted', public: 'Public' };
	return [
		{ label: 'Length', value: `About ${recipe.target_seconds} seconds` },
		{ label: 'Video size', value: recipe.video_resolution },
		{ label: 'Smooth scenes', value: recipe.keyframes === false ? 'Off' : 'On' },
		{ label: 'Who speaks', value: recipe.voice_style === 'narrator' ? `A narrator, ${recipe.narrator_name}`
			: recipe.voice_style === 'characters' ? 'The characters' : 'As before' },
		{ label: 'Look pictures', value: recipe.look_setting_key || recipe.look_cast_key
			? recipe.match_look ? 'Used in every new video' : 'Made, switched off' : 'None yet' },
		{ label: 'Approval', value: recipeApproval(recipe) },
		{ label: 'On YouTube', value: visibility[recipe.visibility] }
	];
}
