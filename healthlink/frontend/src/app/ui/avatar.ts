import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

const TINTS = ['tint-a', 'tint-b', 'tint-c', 'tint-d'];

/** Initials avatar. Stands in for doctor photos, which we don't have. */
@Component({
  selector: 'hl-avatar',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '[class]': 'tint()', '[style.--size.px]': 'size()', role: 'img', '[attr.aria-label]': 'name()' },
  template: `{{ initials() }}`,
  styles: `
    :host {
      inline-size: var(--size); block-size: var(--size); flex: none;
      display: grid; place-items: center; border-radius: 50%;
      font: 600 calc(var(--size) * 0.36) / 1 var(--font-display);
      letter-spacing: 0.02em;
    }
    :host(.tint-a) { background: #dcebf7; color: #0b4a86; }
    :host(.tint-b) { background: #d9f0ee; color: #0d5f5a; }
    :host(.tint-c) { background: #f6e8d8; color: #7a4512; }
    :host(.tint-d) { background: #e4e9f0; color: #2c3e55; }
  `,
})
export class Avatar {
  readonly name = input.required<string>();
  readonly size = input(48);

  protected readonly initials = computed(() =>
    this.name().replace(/^Dr\.?\s+/i, '').split(/\s+/).map((p) => p[0]).slice(0, 2).join('').toUpperCase(),
  );
  protected readonly tint = computed(() => {
    let h = 0;
    for (const ch of this.name()) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    return TINTS[h % TINTS.length];
  });
}
