import { ChangeDetectionStrategy, Component, computed, effect, inject, signal } from '@angular/core';

import { BookingStore } from '../core/booking.store';
import { formatWhen } from '../core/time';
import { Toast } from '../core/toast';
import { Icon } from '../ui/icon';
import { AiKey } from '../core/ai-key';
import { AssistantPanel } from './assistant-panel';
import { BookingPanel } from './booking-panel';
import { ConsultationList } from './consultation-list';
import { DoctorList } from './doctor-list';

@Component({
  selector: 'hl-patient-home',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DoctorList, ConsultationList, BookingPanel, AssistantPanel, Icon],
  styles: `
    .hero-inner { flex-wrap: wrap; }
    .assistant-btn { margin-inline-start: auto; white-space: nowrap; }
    @media (max-width: 720px) { .assistant-btn { margin-inline-start: 0; white-space: normal; } }
  `,
  template: `
    <section class="hero">
      <div class="wrap hero-inner">
        <span class="hero-icon"><hl-icon name="stethoscope" [size]="26" /></span>
        <div>
          <p class="eyebrow">Welcome to HealthLink</p>
          <h1>Consult a Doctor</h1>
          <p class="lede">Chat or video call with a licensed doctor, 9am–10pm daily.</p>
        </div>
        @if (assistantAvailable()) {
          <button class="btn btn-primary assistant-btn" type="button" (click)="assistantOpen.set(true)">
            <hl-icon name="chat" [size]="16" /> Not sure who to see? Ask the assistant
          </button>
        }
      </div>
    </section>

    @if (assistantOpen()) {
      <hl-assistant-panel (closed)="assistantOpen.set(false)" />
    }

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
  private ai = inject(AiKey);

  /** The booking assistant (AI agent) is shown when the server can run it; a key can be added in AI settings. */
  protected readonly assistantAvailable = computed(() => !!this.ai.status()?.assistant);
  protected readonly assistantOpen = signal(false);

  constructor() {
    this.store.loadDoctors();
    this.store.loadConsultations();

    effect(() => {
      if (this.ai.openAssistant() && this.assistantAvailable()) {
        this.ai.openAssistant.set(false);
        this.assistantOpen.set(true);
      }
    });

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
      document.body.style.overflow = this.store.selectedDoctor() || this.assistantOpen() ? 'hidden' : '';
    });
  }
}
