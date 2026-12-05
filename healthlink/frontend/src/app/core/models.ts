export type ConsultationType = 'chat' | 'video';
/** needs_review: held by red-flag triage until a nurse decides; redirected: referred to emergency care. */
export type ConsultationStatus = 'scheduled' | 'completed' | 'needs_review' | 'redirected';

export interface Triage {
  flags: string[];
  review: 'held' | 'cleared' | 'redirected' | null;
  note: string | null;
  reviewed_at: string | null;
  advice: string;
}

export interface Patient {
  id: string;
  name: string;
  initials: string;
  role: string;
}

export interface Doctor {
  id: string;
  name: string;
  specialty: string;
  languages: string[];
  years_experience: number;
  available_now: boolean;
  next_available_at: string | null;
}

export interface Availability {
  doctor_id: string;
  slot_minutes: number;
  timezone: string;
  slots: string[];
}

export interface Consultation {
  id: string;
  type: ConsultationType;
  scheduled_at: string;
  duration_minutes: number;
  reason: string;
  created_at: string;
  status: ConsultationStatus;
  triage: Triage | null;
  doctor: { id: string; name: string; specialty: string };
}

export interface PatientSummary {
  id: string;
  name: string;
  age?: number;
  sex?: string;
}

/** Doctor-side row: same consultation, plus who the patient is. */
export interface DoctorConsultation extends Consultation {
  patient: PatientSummary;
}

export interface BookingRequest {
  doctor_id: string;
  type: ConsultationType;
  scheduled_at: string;
  reason: string;
}
