import { api } from './api';
import type { Settings } from './types';

export const practiceState = $state({ on: false, known: false });

let revision = 0;
let applied = 0;

function applyPractice(on: boolean, at: number) {
	// A late Settings response must not overwrite a newer read or confirmed save.
	if (at < applied) return;
	applied = at;
	practiceState.on = on;
	practiceState.known = true;
}

export function setPractice(on: boolean) {
	applyPractice(on, ++revision);
}

export async function readPracticeSettings(): Promise<Settings> {
	const readAt = ++revision;
	const settings = await api.get<Settings>('/settings');
	applyPractice(settings.practice_mode, readAt);
	return settings;
}

export async function refreshPractice() {
	try {
		await readPracticeSettings();
	} catch {
		// Keep the last confirmed value; pages report real problems themselves.
	}
}
