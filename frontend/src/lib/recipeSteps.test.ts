import { describe, expect, it } from 'vitest';
import helpArticles from '../../../backend/app/help_articles.json';
import { blankRecipe, firstInvalidStep, recipeInput, recipeSteps, stepForField, stepSummaries } from './recipeSteps';
import type { RecipeStep } from './recipeSteps';
import type { Pipeline, PipelineInput } from './types';
import { withVoiceStyle } from './voiceStyle';

// The contract for lib/recipeSteps.ts (the steps of the recipe form, held in ?step=).
//   type RecipeStep = 'start' | 'idea' | 'look' | 'length' | 'schedule'
//   recipeSteps(mode: 'new' | 'edit'): { id: RecipeStep; label: string }[]
//     The steps in order, labelled as in the mockups. Edit has no start step.
//   stepForField(fieldId: string): RecipeStep | null
//     The step that holds a `field-…` id (for "Show me"). field-estimate is always
//     visible, so it and any unknown id give null.
//   firstInvalidStep(form: PipelineInput):
//       { step: RecipeStep; field: string; message: string } | null
//     The first missing or out-of-range value in step order: the step to open, the
//     `field-…` id to focus and one plain sentence. null when the form can be saved.
//   stepSummaries(form: PipelineInput, presetName?: string): Record<RecipeStep, string>
//     The live line under each step card ("30 seconds, 1080p").

const NEW_STEPS = [
	{ id: 'start', label: 'Start' },
	{ id: 'idea', label: 'The idea' },
	{ id: 'look', label: 'Look and sound' },
	{ id: 'length', label: 'Length and quality' },
	{ id: 'schedule', label: 'Schedule and publishing' }
];

// Every `field-…` id in the recipe form and its step: the plan's step table plus
// manager decision 5.
const FIELD_STEPS: Record<string, RecipeStep | null> = {
	'field-presets': 'start',
	'field-describe': 'start',
	'field-name': 'idea',
	'field-niche': 'idea',
	'field-objective': 'idea',
	'field-audience': 'idea',
	'field-region-notes': 'idea',
	'field-genre': 'look',
	'field-art-style': 'look',
	'field-voice-style': 'look',
	'field-narrator-name': 'look',
	'field-narrator-voice': 'look',
	'field-target-seconds': 'length',
	'field-video-resolution': 'length',
	'field-keyframes': 'length',
	'field-clip-seconds': 'length',
	'field-clip-buffer': 'length',
	'field-every-days': 'schedule',
	'field-videos-per-run': 'schedule',
	'field-approval-mode': 'schedule',
	'field-auto-approve-score': 'schedule',
	'field-visibility': 'schedule',
	'field-extra-notes': 'schedule',
	'field-estimate': null
};

// The recipe form's sources only, so a field- id on another screen is not a recipe field.
const SOURCES = import.meta.glob<string>(
	[
		'./components/recipe-form/*.svelte',
		'./components/RecipeForm.svelte',
		'./components/VoiceStyle.svelte',
		'./components/EstimateCard.svelte'
	],
	{ query: '?raw', import: 'default', eager: true }
);

// GET /presets as the server serves it (app/api/pipelines.py list_presets), trimmed to
// what differs between the five; every text field is filled in on each.
const SHARED = {
	niche: 'Cute and surprising animal moments',
	objective: 'Delight viewers and earn shares with charming animal stories',
	audience: 'Animal lovers of all ages, especially families',
	region_notes: 'Plain international English',
	genre: 'Feel-good animal stories',
	art_style: 'Soft, friendly cartoon animals in bright colours',
	videos_per_run: 1,
	approval_mode: 'manual',
	auto_approve_score: 8,
	visibility: 'private',
	extra_notes: 'No scary or sad endings.',
	video_resolution: '1080p',
	clip_seconds: 15,
	clip_buffer_pct: 10,
	keyframes: true,
	narrator_voice_prompt: 'a warm, clear female voice, friendly and calm, at a steady pace'
} as const;

const SERVED: PipelineInput[] = [
	{ name: 'Educational', target_seconds: 35, every_days: 2, voice_style: 'narrator', narrator_name: 'Theo' },
	{ name: 'Animals', target_seconds: 25, every_days: 1, voice_style: 'narrator', narrator_name: 'Poppy' },
	{ name: 'Comedy', target_seconds: 20, every_days: 2, voice_style: 'characters', narrator_name: 'Nova' },
	{ name: 'Motivation', target_seconds: 30, every_days: 3, voice_style: 'narrator', narrator_name: 'Sage' },
	{ name: 'Facts', target_seconds: 25, every_days: 1, voice_style: 'narrator', narrator_name: 'Juno' }
].map((preset) => ({ ...SHARED, ...preset }) as PipelineInput);

// The page's rule for a picked preset (routes/pipelines/new/+page.svelte).
const picked = (preset: PipelineInput): PipelineInput =>
	withVoiceStyle({ ...preset, keyframes: preset.keyframes ?? true });

const animals = () => picked(SERVED[1]);

describe('recipeSteps', () => {
	it('lists five steps for a new recipe and four, without Start, for a change', () => {
		expect(recipeSteps('new')).toEqual(NEW_STEPS);
		expect(recipeSteps('edit')).toEqual(NEW_STEPS.slice(1));
	});
});

describe('stepForField', () => {
	it.each(Object.entries(FIELD_STEPS))('puts %s on step %s', (id, step) => {
		expect(stepForField(id)).toBe(step);
	});

	it('knows every field id the recipe form has', () => {
		const inForm = new Set(
			Object.values(SOURCES).flatMap((source) =>
				[...source.matchAll(/id="(field-[a-z0-9-]+)"/g)].map((match) => match[1])
			)
		);
		expect([...inForm].sort()).toEqual(Object.keys(FIELD_STEPS).sort());
	});

	it('opens a step for every recipe-form "Show me" in the help articles', () => {
		const highlights = (helpArticles as { show_me?: { href: string; highlight: string } }[])
			.filter((article) => article.show_me?.href === '/pipelines/new')
			.map((article) => article.show_me!.highlight);
		expect(highlights).toContain('field-name');
		for (const id of highlights.filter((id) => id !== 'field-estimate')) {
			expect(stepForField(id), id).not.toBeNull();
		}
	});
});

describe('firstInvalidStep', () => {
	it('sends an empty name back to The idea', () => {
		const found = firstInvalidStep({ ...animals(), name: '' });
		expect(found).toMatchObject({ step: 'idea', field: 'field-name' });
		expect(found?.message).toBeTruthy();
	});

	it.each([14, 61])('sends a length of %s seconds back to Length and quality', (seconds) => {
		expect(firstInvalidStep({ ...animals(), target_seconds: seconds })).toMatchObject({
			step: 'length',
			field: 'field-target-seconds'
		});
	});

	it.each([2, 16, Number.NaN])('sends a clip length of %s back to Length and quality', (seconds) => {
		expect(firstInvalidStep({ ...animals(), clip_seconds: seconds })).toMatchObject({
			step: 'length',
			field: 'field-clip-seconds'
		});
	});

	it('reports the earliest step when several are wrong', () => {
		expect(firstInvalidStep({ ...animals(), name: '', target_seconds: 90 })?.step).toBe('idea');
	});

	it.each(SERVED.map((preset) => [preset.name, preset] as const))(
		'lets the %s preset be saved as it is picked',
		(_, preset) => {
			expect(firstInvalidStep(picked(preset))).toBeNull();
		}
	);
});

// The five look-picture fields (docs/16-look-pictures.md). recipeInput lists fields one
// by one, so a field it forgets is dropped on every edit and pause.
const LOOK_FIELDS = [
	'match_look',
	'look_setting_words',
	'look_cast_words',
	'look_setting_key',
	'look_cast_key'
] as const;

describe('look pictures on the recipe', () => {
	const saved = (look: Partial<Pipeline>): Pipeline => ({
		...animals(),
		id: 7,
		created_at: '2026-11-30 09:00:00',
		active: true,
		last_run_at: null,
		...look
	}) as Pipeline;

	// Switched off with pictures, so a field reset to its new-recipe default shows up.
	const MADE = {
		match_look: false,
		look_setting_words: 'cosy forests, small villages',
		look_cast_words: 'different ages, a few animals',
		look_setting_key: `looks/${'a'.repeat(32)}.png`,
		look_cast_key: `looks/${'b'.repeat(32)}-practice.png`
	};
	const NONE = {
		match_look: true,
		look_setting_words: '',
		look_cast_words: '',
		look_setting_key: null,
		look_cast_key: null
	};

	it.each([
		['made and switched off', MADE],
		['none yet', NONE]
	])('recipeInput keeps the five fields (%s)', (_, look) => {
		const input = recipeInput(saved(look));
		for (const field of LOOK_FIELDS) expect(input[field], field).toEqual(look[field]);
	});

	it('starts a blank recipe matching its pictures, with no words and no pictures', () => {
		expect(blankRecipe()).toMatchObject(NONE);
	});
});

describe('stepSummaries', () => {
	it('sums up each step in a few words', () => {
		const summary = stepSummaries({ ...animals(), target_seconds: 30, every_days: 2 }, 'Animals');
		expect(summary.start).toBe('From Animals');
		expect(summary.idea).toBe('Cute and surprising animal moments');
		expect(summary.look).toContain('narrator Poppy');
		expect(summary.length).toBe('30 seconds, 1080p');
		expect(summary.schedule).toBe('Every 2 days, private');
	});

	it('names the narrator only when there is one', () => {
		expect(stepSummaries({ ...animals(), voice_style: 'legacy' }).look).not.toContain('Poppy');
		const comedy = stepSummaries(picked(SERVED[2])).look;
		expect(comedy).toMatch(/characters/i);
		expect(comedy).not.toContain('Nova');
	});

	it('never says "1 days"', () => {
		expect(stepSummaries(animals()).schedule).not.toMatch(/\b1 days\b/);
	});
});
