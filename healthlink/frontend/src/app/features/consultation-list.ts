import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { BookingStore } from '../core/booking.store';
import { Consultation } from '../core/models';
import { statusClass, statusLabel } from '../core/status';
import { formatWhen } from '../core/time';
import { Icon } from '../ui/icon';

@Component({
  selector: 'hl-consultation-list',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Icon],
  template: `
    <section class="card panel" aria-labelledby="mine-h">
      <header class="panel-head">
        <hl-icon name="calendar" [size]="20" class="head-icon" />
        <div>
          <h2 id="mine-h">My Consultations</h2>
          <p>Your upcoming and past consultations.</p>
        </div>
      </header>

      @switch (store.consultations().status) {
        @case ('loading') {
          <ul class="list" aria-busy="true">
            @for (i of [1, 2]; track i) { <li class="skeleton"></li> }
          </ul>
        }
        @case ('error') {
          <div class="state" role="alert">
            <p>{{ errorText() }}</p>
            <button class="btn btn-ghost" type="button" (click)="store.loadConsultations()">Try again</button>
          </div>
        }
        @case ('ready') {
          @if (items().length === 0) {
            <div class="state"><p>No consultations yet. Book one from the list of doctors.</p></div>
          } @else {
            <ul class="list">
              @for (c of items(); track c.id) {
                <li>
                  <details class="item" [class.fresh]="store.justBookedId() === c.id">
                    <summary>
                      <span class="type" [class.video]="c.type === 'video'">
                        <hl-icon [name]="c.type === 'video' ? 'video' : 'chat'" [size]="18" />
                      </span>
                      <span class="body">
                        <span class="top">
                          <strong>{{ c.doctor.name }}</strong>
                          <span [class]="statusClass(c.status)">{{ statusLabel(c.status) }}</span>
                        </span>
                        <span class="meta">{{ c.doctor.specialty }} · {{ c.type === 'video' ? 'Video Call' : 'Chat' }}</span>
                        <span class="meta when"><hl-icon name="calendar" [size]="13" />
                          <time [attr.datetime]="c.scheduled_at">{{ when(c.scheduled_at) }}</time></span>
                      </span>
                      <hl-icon name="chevron-right" [size]="18" class="chev" />
                    </summary>
                    <dl class="details">
                      <div><dt>Reason</dt><dd>{{ c.reason }}</dd></div>
                      @if (c.triage; as t) {
                        <div><dt>Review</dt><dd>
                          @switch (t.review) {
                            @case ('held') { A nurse is reviewing your symptoms before confirming. If they get worse, call 999. }
                            @case ('cleared') { A nurse confirmed this consultation{{ t.note ? ': ' + t.note : '.' }} }
                            @case ('redirected') { A nurse advised emergency care instead{{ t.note ? ': ' + t.note : '.' }} }
                          }
                        </dd></div>
                      }
                      <div><dt>Duration</dt><dd>{{ c.duration_minutes }} minutes</dd></div>
                      <div><dt>Reference</dt><dd class="ref">{{ c.id }}</dd></div>
                    </dl>
                  </details>
                </li>
              }
            </ul>
          }
        }
      }
    </section>
  `,
  styleUrl: './panel.css',
  styles: `
    .skeleton { block-size: 76px; border-radius: var(--radius); background: #f1f5f9; }
    .item { border: 1px solid var(--line); border-radius: var(--radius); transition: border-color 300ms ease, background-color 300ms ease; }
    .item.fresh { border-color: var(--ok); background: #f6fbf8; }
    summary {
      display: grid; grid-template-columns: auto 1fr auto; gap: 12px; align-items: start;
      padding: 12px; cursor: pointer; list-style: none; border-radius: var(--radius);
    }
    summary::-webkit-details-marker { display: none; }
    .type { display: grid; place-items: center; inline-size: 36px; block-size: 36px; border-radius: 10px; background: var(--teal-tint); color: var(--teal); }
    .type.video { background: var(--brand-tint); color: var(--brand); }
    .body { display: grid; gap: 2px; min-inline-size: 0; }
    .top { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
    strong { font: 700 14px/1.3 var(--font-display); }
    .meta { font-size: 13px; color: var(--muted); }
    .when { display: inline-flex; align-items: center; gap: 6px; font-variant-numeric: tabular-nums; }
    .chev { color: var(--muted); align-self: center; transition: transform 150ms ease; }
    details[open] .chev { transform: rotate(90deg); }
    .details { margin: 0; padding: 0 12px 12px 60px; display: grid; gap: 6px; font-size: 13px; }
    .details div { display: grid; grid-template-columns: 80px 1fr; gap: 8px; }
    dt { color: var(--muted); }
    dd { margin: 0; color: var(--ink-2); overflow-wrap: anywhere; }
    .ref { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
    @media (max-width: 520px) { .details { padding-left: 12px; } }
  `,
})
export class ConsultationList {
  protected readonly store = inject(BookingStore);
  protected readonly when = formatWhen;
  protected readonly statusLabel = statusLabel;
  protected readonly statusClass = statusClass;

  protected items(): Consultation[] {
    const s = this.store.consultations();
    return s.status === 'ready' ? s.data : [];
  }

  protected errorText(): string {
    const s = this.store.consultations();
    return s.status === 'error' ? s.message : '';
  }
}
