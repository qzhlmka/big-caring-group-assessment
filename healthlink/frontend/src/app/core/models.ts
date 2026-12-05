export type ConsultationType = 'chat' | 'video';
export type ConsultationStatus = 'scheduled' | 'completed';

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
