import { ChangeDetectionStrategy, Component, effect, inject } from '@angular/core';

import { BookingStore } from '../core/booking.store';
import { formatWhen } from '../core/time';
import { Toast } from '../core/toast';
import { Icon } from '../ui/icon';
import { BookingPanel } from './booking-panel';
import { ConsultationList } from './consultation-list';
import { DoctorList } from './doctor-list';

@Component({
  selector: 'hl-patient-home',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DoctorList, ConsultationList, BookingPanel, Icon],
  template: `
    <section class="hero">
      <div class="wrap hero-inner">
        <span class="hero-icon"><hl-icon name="stethoscope" [size]="26" /></span>
        <div>
          <p class="eyebrow">Welcome to HealthLink</p>
          <h1>Consult a Doctor</h1>
          <p class="lede">Chat or video call with a licensed doctor, 9am–10pm daily.</p>
        </div>
      </div>
    </section>

    <div class="wrap grid">
      <hl-doctor-list />
      <hl-consultation-list />
    </div>

    @if (store.selectedDoctor(); as d) {
      <hl-booking-panel [doctor]="d" />
    }
  `,
})
export class PatientHome {
  protected readonly store = inject(BookingStore);
  private toast = inject(Toast);

  constructor() {
    this.store.loadDoctors();
    this.store.loadConsultations();

    effect(() => {
      const id = this.store.justBookedId();
      const s = this.store.consultations();
      if (!id || s.status !== 'ready') return;
      const c = s.data.find((x) => x.id === id);
      if (!c) return;
      this.toast.show(c.status === 'needs_review'
        ? `Sent for nurse review: ${c.doctor.name}, ${formatWhen(c.scheduled_at)}.`
        : `Booked: ${c.type === 'video' ? 'video call' : 'chat'} with ${c.doctor.name}, ${formatWhen(c.scheduled_at)}.`);
    });

    // Lock page scroll behind the booking sheet.
    effect(() => {
      document.body.style.overflow = this.store.selectedDoctor() ? 'hidden' : '';
    });
  }
}
