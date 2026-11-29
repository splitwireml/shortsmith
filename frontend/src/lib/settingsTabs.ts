import type { Settings } from './types';

export type SettingsTab = 'money' | 'youtube' | 'api-keys' | 'storage' | 'advanced' | 'app-updates';

export const settingsTabs: { id: SettingsTab; label: string }[] = [
	{ id: 'money', label: 'Money and practice' },
	{ id: 'youtube', label: 'YouTube' },
	{ id: 'api-keys', label: 'API keys' },
	{ id: 'storage', label: 'Storage' },
	{ id: 'advanced', label: 'Advanced' },
	{ id: 'app-updates', label: 'App updates' }
];

const highlights = new Map<string, SettingsTab>([
	['setting-monthly-budget', 'money'], ['setting-per-video-cap', 'money'], ['setting-practice-mode', 'money'],
	['youtube', 'youtube'], ['youtube-connect', 'youtube'], ['api-keys', 'api-keys'],
	['setting-retention-days', 'storage'], ['setting-max-storage', 'storage'],
	['advanced-settings', 'advanced'], ['media-choices', 'advanced'], ['app-updates', 'app-updates']
]);

export function tabForHighlight(id: string): SettingsTab {
	return highlights.get(id) ?? 'money';
}

export const setupSteps = [
	'Check everything is working', 'Connect YouTube', 'Create your first recipe', 'Set a budget', 'Make a practice video'
];
const oldStepIds = ['check', 'connect', 'recipe', 'budget', 'practice'];

export function setupStep(value: string | null, remembered: number): number {
	if (value === null) return remembered;
	if (/^[1-5]$/.test(value)) return Number(value) - 1;
	// Recipe creation still returns to the named steps.
	return Math.max(0, oldStepIds.indexOf(value));
}

export const wordingRows = [
	{ role: 'planner', label: 'Planning the video', hint: 'Writes the idea, title and scene-by-scene plan.' },
	{ role: 'reviewer', label: 'Checking the finished video', hint: 'Watches the video, scores it and names any bad clip.' },
	{ role: 'analyst', label: 'Learning from results', hint: 'Studies viewer numbers and writes short lessons.' },
	{ role: 'helper', label: 'Help answers and filling in recipes', hint: 'Answers questions and fills in a recipe from one sentence.' }
] as const;

export const numberSettings = [
	{ tab: 'money', name: 'monthly_budget_usd', id: 'monthly-budget', label: 'Monthly budget', min: 0, step: 0.5, prefix: '$',
		hint: 'The most Shortsmith may spend in a month, across everything. If a paid step would go over, the video stops and nothing is spent.' },
	{ tab: 'money', name: 'per_video_cap_usd', id: 'per-video-cap', label: 'Most one video may cost', min: 0, step: 0.5, prefix: '$',
		hint: 'A safety net for a single video. If making it would cost more than this, it stops before the money is spent and explains why.' },
	{ tab: 'storage', name: 'retention_days', id: 'retention-days', label: 'Keep video files for', min: 1, step: 1, suffix: 'days',
		hint: 'After this, clean-up removes old video files to free space. Published videos stay on YouTube, and notes and money records are always kept.' },
	{ tab: 'storage', name: 'max_storage_gb', id: 'max-storage', label: 'Most room videos may take up', min: 0.5, step: 0.5, suffix: 'GB',
		hint: 'If the folder holding video files grows past this size, the oldest files are removed first until there is room again.' }
] as const;

export function invalidSetting(form: Settings) {
	for (const { tab, name, id, min, step } of numberSettings) {
		const value = form[name];
		if (!Number.isFinite(value) || value < min || !Number.isInteger((value - min) / step)) {
			return { tab, id: `input-${id}`, message: 'Enter a valid number before saving.' };
		}
	}
	const models = [...wordingRows.map(({ role }) => role), 'video', 'image', 'voice'] as const;
	const blank = models.find((role) => !form[`${role}_model`].trim());
	if (blank) return { tab: 'advanced', id: `input-${blank}-model`, message: 'Enter a model name before saving.' };
	if (form.voice_provider !== 'google' && !form.narrator_voice.trim()) {
		return { tab: 'advanced', id: 'input-narrator-voice', message: 'Enter a narrator voice before saving.' };
	}
	return null;
}
