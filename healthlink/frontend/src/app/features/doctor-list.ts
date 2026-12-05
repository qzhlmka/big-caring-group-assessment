import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { BookingStore } from '../core/booking.store';
import { Doctor } from '../core/models';
import { formatWhen } from '../core/time';
import { Avatar } from '../ui/avatar';
import { Icon } from '../ui/icon';

@Component({
  selector: 'hl-doctor-list',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Avatar, Icon],
  template: `
    <section class="card panel" aria-labelledby="doctors-h">
      <header class="panel-head">
        <hl-icon name="users" [size]="20" class="head-icon" />
        <div>
          <h2 id="doctors-h">Available Doctors</h2>
          <p>Find the right doctor for your needs. All doctors take online consultations.</p>
        </div>
      </header>

      @switch (store.doctors().status) {
        @case ('loading') {
          <ul class="list" aria-busy="true">
            @for (i of [1, 2, 3]; track i) { <li class="doctor skeleton"></li> }
          </ul>
        }
        @case ('error') {
          <div class="state" role="alert">
            <p>{{ errorText() }}</p>
            <button class="btn btn-ghost" type="button" (click)="store.loadDoctors()">Try again</button>
          </div>
        }
        @case ('ready') {
          <ul class="list">
            @for (d of doctors(); track d.id) {
              <li class="doctor" [class.selected]="store.selectedDoctorId() === d.id">
                <hl-avatar [name]="d.name" [size]="52" />
                <div class="info">
                  <h3>{{ d.name }}</h3>
                  <p class="spec"><hl-icon name="stethoscope" [size]="14" />{{ d.specialty }}</p>
                  @if (d.available_now) {
                    <p class="avail now"><span class="dot"></span>Available now</p>
                  } @else if (d.next_available_at) {
                    <p class="avail"><span class="dot"></span>Next: {{ when(d.next_available_at) }}</p>
                  } @else {
                    <p class="avail"><span class="dot"></span>Fully booked</p>
                  }
                </div>
                <button class="btn btn-primary" type="button"
                        [disabled]="!d.next_available_at"
                        [attr.aria-label]="'Book consultation with ' + d.name"
                        (click)="store.open(d.id)">
                  <hl-icon name="calendar" [size]="16" />
                  <span>Book Consultation</span>
                </button>
              </li>
            }
          </ul>
        }
      }
    </section>
  `,
  styleUrl: './panel.css',
  styles: `
    .doctor {
      display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 14px;
      padding: 14px; border: 1px solid var(--line); border-radius: var(--radius);
      transition: border-color 120ms ease, background-color 120ms ease;
    }
    .doctor.selected { border-color: var(--brand); background: #f5f9fd; }
    .doctor.skeleton { block-size: 82px; background: linear-gradient(90deg, #f1f5f9, #f8fafc, #f1f5f9); }
    .info { min-inline-size: 0; }
    h3 { font-size: 15px; font-weight: 700; line-height: 1.3; }
    .spec, .avail { margin: 3px 0 0; display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--muted); }
    .avail .dot { background: var(--line-strong); }
    .avail.now { color: var(--ok); font-weight: 500; }
    .avail.now .dot { background: var(--ok); }

    @media (max-width: 520px) {
      .doctor { grid-template-columns: auto 1fr; }
      .doctor .btn { grid-column: 1 / -1; inline-size: 100%; }
    }
  `,
})
export class DoctorList {
  protected readonly store = inject(BookingStore);
  protected readonly when = formatWhen;

  protected doctors(): Doctor[] {
    const s = this.store.doctors();
    return s.status === 'ready' ? s.data : [];
  }

  protected errorText(): string {
    const s = this.store.doctors();
    return s.status === 'error' ? s.message : '';
  }
}
