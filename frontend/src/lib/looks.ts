// Look pictures (docs/16-look-pictures.md): the recipe's defaults and the
// price words under the Make buttons. Plain data so the rules can be tested.

import { formatMoney } from './format';
import type { PipelineInput } from './types';

export interface LookPrice {
	usd: number | null;
	model: string;
	name: string;
	practice: boolean;
}

export function lookPriceText(price: LookPrice): string {
	if (price.practice) return 'Free in practice mode';
	if (price.usd === null) return `Price not known for ${price.name}`;
	return `about ${formatMoney(price.usd)} a picture`;
}

export function lookSpendText(count: number, usd: number): string {
	if (count === 0) return '';
	return `Made here so far: ${count} ${count === 1 ? 'picture' : 'pictures'}, ${formatMoney(usd)}`;
}

type LookFields = Pick<PipelineInput,
	'match_look' | 'look_setting_words' | 'look_cast_words' | 'look_setting_key' | 'look_cast_key'>;

// A new recipe matches its pictures; old recipes keep what the server says.
export const LOOK_DEFAULTS: LookFields = {
	match_look: true,
	look_setting_words: '',
	look_cast_words: '',
	look_setting_key: null,
	look_cast_key: null
};
