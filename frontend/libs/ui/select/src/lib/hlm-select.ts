import { Directive } from '@angular/core';
import { BrnSelect } from '@spartan-ng/brain/select';
import { classes } from '@app/ui/utils';

@Directive({
	selector: 'hlm-select,[hlmSelect]',
	hostDirectives: [
		{
			directive: BrnSelect,
			inputs: ['disabled', 'value', 'isItemEqualToValue', 'itemToString'],
			outputs: ['valueChange'],
		},
	],
})
export class HlmSelect {
	constructor() {
		classes(() => 'space-y-2');
	}
}
