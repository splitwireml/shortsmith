// The recipe form's live estimate comes from the server, priced with
// the same table as the pre-spend budget check. The browser keeps no
// prices of its own.

import { api } from './api';
import type { PipelineInput } from './types';

export interface CostEstimate {
	per_video_usd: number;
	per_month_usd: number;
}

// Only the recipe fields the estimate needs, so callers can pass the
// form value (or a saved recipe) as it is.
export type EstimateInput = Pick<
	PipelineInput,
	| 'target_seconds'
	| 'every_days'
	| 'videos_per_run'
	| 'video_resolution'
	| 'clip_seconds'
	| 'clip_buffer_pct'
	| 'keyframes'
>;

export function fetchEstimate(recipe: EstimateInput): Promise<CostEstimate> {
	const params = new URLSearchParams({
		seconds: String(recipe.target_seconds),
		every_days: String(recipe.every_days),
		videos_per_run: String(recipe.videos_per_run),
		resolution: recipe.video_resolution,
		clip_seconds: String(recipe.clip_seconds),
		clip_buffer_pct: String(recipe.clip_buffer_pct),
		keyframes: String(recipe.keyframes)
	});
	return api.get<CostEstimate>(`/costs/estimate?${params.toString()}`);
}
