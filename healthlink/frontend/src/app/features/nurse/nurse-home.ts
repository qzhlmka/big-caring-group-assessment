import {
  ChangeDetectionStrategy, Component, DestroyRef, ElementRef, computed, inject, signal, viewChild,
} from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiService, errorMessage } from '../../core/api.service';
import { DoctorConsultation, NurseQueue } from '../../core/models';
import { statusClass, statusLabel } from '../../core/status';
import { formatTime, formatWhen } from '../../core/time';
import { Toast } from '../../core/toast';
import { Avatar } from '../../ui/avatar';
import { Icon } from '../../ui/icon';

type Load = { status: 'loading' } | { status: 'ready'; data: NurseQueue } | { status: 'error'; message: string };

/**
 * Triage nurse's review queue: every booking held by red-flag triage, for all
 * doctors. The nurse contacts the patient, then clears the booking for the
 * online consultation or refers the patient to emergency care.
 * Demo: no nurse sign-in.
 */
@Component({
  selector: 'hl-nurse-home',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Avatar, Icon],
  templateUrl: './nurse-home.html',
  styleUrls: ['../panel.css', '../doctor/doctor-home.css', './nurse-home.css'],
})
export class NurseHome {
  private api = inject(ApiService);
  private toast = inject(Toast);

  protected readonly time = formatTime;
  protected readonly when = formatWhen;
  protected readonly statusLabel = statusLabel;
  protected readonly statusClass = statusClass;

  protected readonly queue = signal<Load>({ status: 'loading' });
  protected readonly selectedId = signal<string | null>(null);
  protected readonly reviewNote = signal('');
  protected readonly reviewing = signal(false);
  /** Ticks every 30 s so "waiting" and "starts in" labels stay current. */
  protected readonly now = signal(Date.now());

  private detail = viewChild<ElementRef<HTMLElement>>('detail');

  protected readonly held = computed(() => {
    const q = this.queue();
    return q.status === 'ready' ? q.data.held : [];
  });
  protected readonly reviewed = computed(() => {
    const q = this.queue();
    return q.status === 'ready' ? q.data.reviewed : [];
  });
  protected readonly selected = computed<DoctorConsultation | null>(() => {
    const id = this.selectedId();
    return [...this.held(), ...this.reviewed()].find((c) => c.id === id) ?? this.held().at(0) ?? null;
  });
  /** Held bookings whose appointment is within 2 hours (or already started). */
  protected readonly urgentCount = computed(() =>
    this.held().filter((c) => Date.parse(c.scheduled_at) - this.now() <= 2 * 3600_000).length);

  constructor() {
    this.load(true);
    // New held bookings arrive as patients book; keep the queue fresh.
    const timer = setInterval(() => {
      this.now.set(Date.now());
      this.load(false);
    }, 30_000);
    inject(DestroyRef).onDestroy(() => clearInterval(timer));
  }

  private async load(showLoading: boolean): Promise<void> {
    if (showLoading) this.queue.set({ status: 'loading' });
    try {
      this.queue.set({ status: 'ready', data: await firstValueFrom(this.api.nurseQueue()) });
    } catch (e) {
      if (showLoading) this.queue.set({ status: 'error', message: errorMessage(e) });
    }
  }

  protected retry(): void {
    this.load(true);
  }

  protected errorText(): string {
    const q = this.queue();
    return q.status === 'error' ? q.message : '';
  }

  protected select(c: DoctorConsultation): void {
    this.selectedId.set(c.id);
    this.reviewNote.set('');
    if (window.matchMedia('(max-width: 900px)').matches) {
      queueMicrotask(() => this.detail()?.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    }
  }

  /** "Waiting 25 min" since the patient booked. */
  protected waiting(c: DoctorConsultation): string {
    const mins = Math.max(0, Math.round((this.now() - Date.parse(c.created_at)) / 60_000));
    if (mins < 1) return 'Just booked';
    if (mins < 60) return `Waiting ${mins} min`;
    const h = Math.floor(mins / 60);
    return h < 24 ? `Waiting ${h} h ${mins % 60} min` : `Waiting ${Math.floor(h / 24)} d`;
  }

  /** "Starts in 40 min" / "Start time passed", or null when it's not soon. */
  protected startsIn(c: DoctorConsultation): string | null {
    const mins = Math.round((Date.parse(c.scheduled_at) - this.now()) / 60_000);
    if (mins <= 0) return 'Start time passed';
    if (mins <= 120) return mins < 60 ? `Starts in ${mins} min` : `Starts in ${Math.floor(mins / 60)} h ${mins % 60} min`;
    return null;
  }

  protected async review(c: DoctorConsultation, decision: 'cleared' | 'redirected'): Promise<void> {
    if (this.reviewing()) return;
    this.reviewing.set(true);
    try {
      await firstValueFrom(this.api.reviewConsultation(c.id, decision, this.reviewNote()));
      this.reviewNote.set('');
      this.selectedId.set(null); // move on to the next held booking
      this.toast.show(decision === 'cleared'
        ? `Cleared: ${c.patient.name}'s consultation with ${c.doctor.name} is confirmed.`
        : `Referred: ${c.patient.name} was advised to get emergency care. The slot is free again.`);
      await this.load(false);
    } catch (e) {
      this.toast.show(errorMessage(e));
    } finally {
      this.reviewing.set(false);
    }
  }

  protected typeLabel(c: DoctorConsultation): string {
    return c.type === 'video' ? 'Video call' : 'Chat';
  }
}
