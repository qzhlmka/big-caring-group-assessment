import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import {
  AssistantReply, Availability, BookingRequest, Consultation, Doctor, DoctorConsultation, NurseQueue, Patient,
} from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  // Relative, so it resolves against <base href>: /api in dev, /healthlink/api when
  // served under the combined site.
  private base = 'api';

  me(): Observable<Patient> {
    return this.http.get<Patient>(`${this.base}/me`);
  }

  doctors(): Observable<Doctor[]> {
    return this.http.get<Doctor[]>(`${this.base}/doctors`);
  }

  availability(doctorId: string): Observable<Availability> {
    return this.http.get<Availability>(`${this.base}/doctors/${encodeURIComponent(doctorId)}/availability`);
  }

  consultations(): Observable<Consultation[]> {
    return this.http.get<Consultation[]>(`${this.base}/consultations`);
  }

  doctorConsultations(doctorId: string): Observable<DoctorConsultation[]> {
    return this.http.get<DoctorConsultation[]>(`${this.base}/doctors/${encodeURIComponent(doctorId)}/consultations`);
  }

  /** Bookings held by red-flag triage for every doctor (demo: no nurse sign-in). */
  nurseQueue(): Observable<NurseQueue> {
    return this.http.get<NurseQueue>(`${this.base}/nurse/queue`);
  }

  /** A nurse's decision on a booking held by red-flag triage (demo: no clinician sign-in). */
  reviewConsultation(id: string, decision: 'cleared' | 'redirected', note = ''): Observable<Consultation> {
    return this.http.post<Consultation>(`${this.base}/consultations/${encodeURIComponent(id)}/review`,
      { decision, note }, { headers: { 'X-Requested-With': 'healthlink' } });
  }

  /** One message to the booking assistant (an AI agent). It proposes; it never books. */
  askAssistant(message: string, conversationId: string | null): Observable<AssistantReply> {
    return this.http.post<AssistantReply>(`${this.base}/assistant`,
      { message, conversation_id: conversationId }, { headers: { 'X-Requested-With': 'healthlink' } });
  }

  book(body: BookingRequest): Observable<Consultation> {
    return this.http.post<Consultation>(`${this.base}/consultations`, body);
  }
}

/** Turn an API error into one sentence a patient can act on. */
export function errorMessage(err: unknown): string {
  if (err instanceof HttpErrorResponse) {
    if (err.status === 0) return 'We could not reach HealthLink. Check your connection and try again.';
    const detail = err.error?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) {
      return String(detail[0].msg).replace(/^Value error, /, '');
    }
  }
  return 'Something went wrong. Please try again.';
}
