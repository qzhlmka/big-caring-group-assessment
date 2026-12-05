import {
  ChangeDetectionStrategy, Component, DestroyRef, ElementRef, computed, effect, inject, signal, viewChild,
} from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiService, errorMessage } from '../../core/api.service';
import { BookingStore } from '../../core/booking.store';
import { DoctorConsultation } from '../../core/models';
import { CLINIC_TZ, dayLabel, formatTime, formatWhen } from '../../core/time';
import { statusClass, statusLabel } from '../../core/status';
import { Toast } from '../../core/toast';
import { Avatar } from '../../ui/avatar';
import { Icon } from '../../ui/icon';

type Load = { status: 'loading' } | { status: 'ready'; data: DoctorConsultation[] } | { status: 'error'; message: string };

const hourFmt = new Intl.DateTimeFormat('en-GB', { timeZone: CLINIC_TZ, hour: 'numeric', hour12: false });

/**
 * Doctor workspace (mockup). The queue and patient details are real API data;
 * starting a consultation and saving notes are intentionally not implemented.
 */
@Component({
  selector: 'hl-doctor-home',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Avatar, Icon],
  templateUrl: './doctor-home.html',
  styleUrls: ['../panel.css', './doctor-home.css'],
})
export class DoctorHome {
  private api = inject(ApiService);
  protected readonly store = inject(BookingStore);
  private toast = inject(Toast);

  protected readonly time = formatTime;
  protected readonly when = formatWhen;

  protected readonly rows = signal<Load>({ status: 'loading' });
  protected readonly selectedId = signal<string | null>(null);
  /** Ticks every 30 s so "starts in" labels stay current. */
  protected readonly now = signal(Date.now());

  private detail = viewChild<ElementRef<HTMLElement>>('detail');

  protected readonly doctor = computed(() => {
    const s = this.store.doctors();
    return s.status === 'ready' ? s.data.find((d) => d.id === this.store.actingDoctorId()) ?? null : null;
  });
  protected readonly doctorOptions = computed(() => {
    const s = this.store.doctors();
    return s.status === 'ready' ? s.data : [];
  });

  private all = computed(() => {
    const s = this.rows();
    return s.status === 'ready' ? s.data : [];
  });
  /** Held by red-flag triage: a clinician must clear or redirect these first. */
  protected readonly held = computed(() => this.all().filter((c) => c.status === 'needs_review'));
  protected readonly upcoming = computed(() => this.all().filter((c) => c.status === 'scheduled'));
  protected readonly recent = computed(() =>
    this.all().filter((c) => c.status === 'completed' || c.status === 'redirected').slice(0, 5));
  protected readonly reviewNote = signal('');
  protected readonly reviewing = signal(false);
  protected readonly statusLabel = statusLabel;
  protected readonly statusClass = statusClass;

  protected readonly upcomingByDay = computed(() => {
    const groups: { label: string; items: DoctorConsultation[] }[] = [];
    for (const c of this.upcoming()) {
      const label = dayLabel(c.scheduled_at, new Date(this.now()));
      const last = groups[groups.length - 1];
      if (last?.label === label) last.items.push(c);
      else groups.push({ label, items: [c] });
    }
    return groups;
  });

  protected readonly todayLeft = computed(() =>
    this.upcoming().filter((c) => dayLabel(c.scheduled_at, new Date(this.now())) === 'Today'));

  protected readonly selected = computed<DoctorConsultation | null>(() => {
    const id = this.selectedId();
    return this.all().find((c) => c.id === id) ?? this.held().at(0) ?? this.upcoming().at(0) ?? null;
  });

  /** This patient's earlier consultations with the same doctor. */
  protected readonly history = computed(() => {
    const s = this.selected();
    if (!s) return [];
    return this.all().filter((c) => c.patient.id === s.patient.id && c.id !== s.id && c.status === 'completed');
  });

  protected readonly greeting = computed(() => {
    const h = Number(hourFmt.format(new Date(this.now())));
    return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening';
  });

  protected readonly shortName = computed(() =>
    (this.doctor()?.name ?? '').replace(/^(Dr\.?\s+\S+).*$/, '$1'));

  constructor() {
    effect(() => {
      const id = this.store.actingDoctorId();
      this.selectedId.set(null);
      this.load(id, true);
    });

    // Keep the queue fresh (new bookings from patients) and the clock ticking.
    const timer = setInterval(() => {
      this.now.set(Date.now());
      this.load(this.store.actingDoctorId(), false);
    }, 30_000);
    inject(DestroyRef).onDestroy(() => clearInterval(timer));
  }

  private async load(doctorId: string, showLoading: boolean): Promise<void> {
    if (showLoading) this.rows.set({ status: 'loading' });
    try {
      const data = await firstValueFrom(this.api.doctorConsultations(doctorId));
      if (doctorId === this.store.actingDoctorId()) this.rows.set({ status: 'ready', data });
    } catch (e) {
      if (showLoading) this.rows.set({ status: 'error', message: errorMessage(e) });
    }
  }

  protected retry(): void {
    this.load(this.store.actingDoctorId(), true);
  }

  protected errorText(): string {
    const s = this.rows();
    return s.status === 'error' ? s.message : '';
  }

  protected switchDoctor(ev: Event): void {
    this.store.actingDoctorId.set((ev.target as HTMLSelectElement).value);
  }

  protected select(c: DoctorConsultation): void {
    this.selectedId.set(c.id);
    // On narrow screens the detail sits below the list: bring it into view.
    if (window.matchMedia('(max-width: 900px)').matches) {
      queueMicrotask(() => this.detail()?.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    }
  }

  /** 'Starts in 25 min', 'In progress', or null when it's not soon. */
  protected relative(c: DoctorConsultation): string | null {
    const start = Date.parse(c.scheduled_at);
    const end = start + c.duration_minutes * 60_000;
    const now = this.now();
    if (now >= start && now < end) return 'In progress';
    const mins = Math.round((start - now) / 60_000);
    if (mins > 0 && mins <= 120) return mins < 60 ? `Starts in ${mins} min` : `Starts in ${Math.floor(mins / 60)} h ${mins % 60} min`;
    return null;
  }

  protected async review(c: DoctorConsultation, decision: 'cleared' | 'redirected'): Promise<void> {
    if (this.reviewing()) return;
    this.reviewing.set(true);
    try {
      await firstValueFrom(this.api.reviewConsultation(c.id, decision, this.reviewNote()));
      this.reviewNote.set('');
      this.toast.show(decision === 'cleared'
        ? `Cleared: ${c.patient.name}'s consultation is confirmed.`
        : `Referred: ${c.patient.name} was advised to get emergency care. The slot is free again.`);
      await this.load(this.store.actingDoctorId(), false);
    } catch (e) {
      this.toast.show(errorMessage(e));
    } finally {
      this.reviewing.set(false);
    }
  }

  protected start(c: DoctorConsultation): void {
    this.toast.show(`Mockup: the ${c.type === 'video' ? 'video call' : 'chat'} room isn't part of this demo.`, 4000);
  }

  protected typeLabel(c: DoctorConsultation): string {
    return c.type === 'video' ? 'Video call' : 'Chat';
  }
}
