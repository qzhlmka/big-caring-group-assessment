import {
  ChangeDetectionStrategy, Component, ElementRef, computed, effect, inject, input, signal, viewChild,
} from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { AiKey, TRIAGE_EXAMPLE } from '../core/ai-key';
import { ApiService, errorMessage } from '../core/api.service';
import { BookingStore } from '../core/booking.store';
import { Consultation, ConsultationType, Doctor } from '../core/models';
import { formatTime, groupByDay } from '../core/time';
import { Avatar } from '../ui/avatar';
import { Icon } from '../ui/icon';

const REASON_MAX = 500;
const REASON_MIN = 5;

@Component({
  selector: 'hl-booking-panel',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Avatar, Icon],
  host: { '(document:keydown.escape)': 'close()' },
  templateUrl: './booking-panel.html',
  styleUrl: './booking-panel.css',
})
export class BookingPanel {
  private api = inject(ApiService);
  private store = inject(BookingStore);
  protected readonly ai = inject(AiKey);
  protected readonly triageExample = TRIAGE_EXAMPLE;

  readonly doctor = input.required<Doctor>();

  protected readonly reasonMax = REASON_MAX;
  protected readonly time = formatTime;

  protected readonly type = signal<ConsultationType>('chat');
  protected readonly slot = signal('');
  protected readonly reason = signal('');
  protected readonly slots = signal<string[] | null>(null);
  protected readonly slotsError = signal<string | null>(null);
  protected readonly submitting = signal(false);
  protected readonly serverError = signal<string | null>(null);
  protected readonly triedSubmit = signal(false);
  /** Set when triage held the booking: show emergency guidance instead of closing. */
  protected readonly held = signal<Consultation | null>(null);

  protected readonly groups = computed(() => groupByDay(this.slots() ?? []));
  protected readonly reasonLength = computed(() => this.reason().length);

  protected readonly slotError = computed(() => (this.slot() ? null : 'Choose a time for your consultation.'));
  protected readonly reasonError = computed(() => {
    const r = this.reason().trim();
    if (!r) return 'Tell the doctor briefly why you are booking.';
    if (r.length < REASON_MIN) return 'Please add a little more detail.';
    return null;
  });

  private closeBtn = viewChild<ElementRef<HTMLButtonElement>>('closeBtn');
  private returnFocusTo: HTMLElement | null = null;

  constructor() {
    // New doctor selected: reset the form and fetch that doctor's open slots.
    effect(() => {
      const d = this.doctor();
      this.type.set('chat');
      this.reason.set('');
      this.serverError.set(null);
      this.triedSubmit.set(false);
      this.held.set(null);
      this.loadSlots(d.id);
    });

    this.returnFocusTo = document.activeElement as HTMLElement | null;
    queueMicrotask(() => this.closeBtn()?.nativeElement.focus());
  }

  /**
   * @param refresh true after a failed booking: keep the patient's choice if
   *   still open, otherwise clear it. Never silently swap in a different time.
   */
  async loadSlots(doctorId: string, refresh = false): Promise<void> {
    this.slotsError.set(null);
    if (!refresh) {
      this.slots.set(null);
      this.slot.set('');
    }
    try {
      const a = await firstValueFrom(this.api.availability(doctorId));
      if (doctorId !== this.doctor().id) return; // user switched doctor meanwhile
      this.slots.set(a.slots);
      if (refresh) {
        if (!a.slots.includes(this.slot())) this.slot.set('');
      } else {
        this.slot.set(a.slots[0] ?? '');
      }
    } catch (e) {
      this.slotsError.set(errorMessage(e));
    }
  }

  private focus(id: string): void {
    queueMicrotask(() => document.getElementById(id)?.focus());
  }

  protected optionLabel(day: string, iso: string): string {
    return `${day}, ${this.time(iso)}`;
  }

  protected onReason(ev: Event): void {
    this.reason.set((ev.target as HTMLTextAreaElement).value.slice(0, REASON_MAX));
  }

  async submit(ev: Event): Promise<void> {
    ev.preventDefault();
    this.triedSubmit.set(true);
    this.serverError.set(null);
    if (this.submitting()) return;
    if (this.slotError()) return this.focus('slot');
    if (this.reasonError()) return this.focus('reason');

    this.submitting.set(true);
    try {
      const created = await firstValueFrom(this.api.book({
        doctor_id: this.doctor().id,
        type: this.type(),
        scheduled_at: this.slot(),
        reason: this.reason().trim(),
      }));
      if (created.status === 'needs_review') {
        // Red-flag symptoms: keep the panel open with emergency guidance.
        this.held.set(created);
        this.focus('held-title');
        return;
      }
      this.restoreFocus();
      await this.store.booked(created);
    } catch (e) {
      this.serverError.set(errorMessage(e));
      // Slot may have been taken by someone else: refresh the list.
      await this.loadSlots(this.doctor().id, true);
      if (!this.slot()) this.focus('slot');
    } finally {
      this.submitting.set(false);
    }
  }

  /** Close after the emergency guidance; the held booking shows in My Consultations. */
  async acknowledgeHeld(): Promise<void> {
    const c = this.held();
    if (!c) return;
    this.restoreFocus();
    await this.store.booked(c);
  }

  close(): void {
    if (this.submitting()) return;
    if (this.held()) { void this.acknowledgeHeld(); return; }
    this.restoreFocus();
    this.store.close();
  }

  private restoreFocus(): void {
    this.returnFocusTo?.focus?.();
  }
}
