import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiService, errorMessage } from './api.service';
import { Consultation, Doctor, Patient } from './models';

type Load<T> = { status: 'loading' } | { status: 'ready'; data: T } | { status: 'error'; message: string };

/** App state in signals. Components read from here; only this talks to the API. */
@Injectable({ providedIn: 'root' })
export class BookingStore {
  private api = inject(ApiService);

  readonly patient = signal<Patient | null>(null);
  readonly doctors = signal<Load<Doctor[]>>({ status: 'loading' });
  readonly consultations = signal<Load<Consultation[]>>({ status: 'loading' });

  readonly selectedDoctorId = signal<string | null>(null);
  readonly selectedDoctor = computed(() => {
    const id = this.selectedDoctorId();
    const d = this.doctors();
    return id && d.status === 'ready' ? d.data.find((x) => x.id === id) ?? null : null;
  });

  /** id of the consultation just booked, for a brief highlight. */
  readonly justBookedId = signal<string | null>(null);

  /** Doctor view: which doctor the demo is "signed in" as. */
  readonly actingDoctorId = signal('d-aiman-rashid');

  init(): void {
    this.api.me().subscribe({ next: (p) => this.patient.set(p), error: () => {} });
  }

  async loadDoctors(): Promise<void> {
    if (this.doctors().status !== 'ready') this.doctors.set({ status: 'loading' });
    try {
      this.doctors.set({ status: 'ready', data: await firstValueFrom(this.api.doctors()) });
    } catch (e) {
      this.doctors.set({ status: 'error', message: errorMessage(e) });
    }
  }

  async loadConsultations(): Promise<void> {
    if (this.consultations().status !== 'ready') this.consultations.set({ status: 'loading' });
    try {
      this.consultations.set({ status: 'ready', data: await firstValueFrom(this.api.consultations()) });
    } catch (e) {
      this.consultations.set({ status: 'error', message: errorMessage(e) });
    }
  }

  open(doctorId: string): void {
    this.selectedDoctorId.set(doctorId);
  }

  close(): void {
    this.selectedDoctorId.set(null);
  }

  async booked(c: Consultation): Promise<void> {
    this.close();
    this.justBookedId.set(c.id);
    await Promise.all([this.loadConsultations(), this.loadDoctors()]);
    setTimeout(() => this.justBookedId.set(null), 6000);
  }
}
