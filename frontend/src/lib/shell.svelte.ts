import { api } from './api';
import { readPracticeSettings } from './practice.svelte';
import type { CostsSummary, Pipeline, Video } from './types';

export const shellState = $state({
	needsYou: 0,
	month: null as CostsSummary['month'] | null,
	onboardingDone: true,
	hasRecipes: null as boolean | null
});

let refreshId = 0;

export async function refreshShell() {
	const id = ++refreshId;
	await Promise.allSettled([
		api.get<Video[]>('/videos?status=awaiting_approval').then((videos) => {
			if (id === refreshId) shellState.needsYou = videos.length;
		}),
		api.get<CostsSummary>('/costs/summary').then(({ month }) => {
			if (id === refreshId) shellState.month = month;
		}),
		readPracticeSettings().then((settings) => {
			if (id === refreshId) shellState.onboardingDone = settings.onboarding_done;
		}),
		api.get<Pipeline[]>('/pipelines').then((recipes) => {
			if (id === refreshId) shellState.hasRecipes = recipes.length > 0;
		})
	]);
}
