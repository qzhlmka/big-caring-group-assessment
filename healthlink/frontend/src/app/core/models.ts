export type ConsultationType = 'chat' | 'video';
/** needs_review: held by red-flag triage until a nurse decides; redirected: referred to emergency care. */
export type ConsultationStatus = 'scheduled' | 'completed' | 'needs_review' | 'redirected';

export interface Triage {
  flags: string[];
  /** The subset of flags raised only by the AI check, which the keyword patterns missed. */
  ai_flags: string[];
  /** The AI's one-sentence explanation for the nurse, when it raised a flag. */
  ai_why: string | null;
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

/** The triage nurse's queue: held bookings for every doctor, and the latest decisions. */
export interface NurseQueue {
  held: DoctorConsultation[];
  reviewed: DoctorConsultation[];
}

/** A booking the assistant proposes; it isn't booked until the patient confirms. */
export interface AssistantProposal {
  doctor: { id: string; name: string; specialty: string };
  type: ConsultationType;
  scheduled_at: string;
  reason: string;
}

export interface AssistantReply {
  conversation_id: string;
  reply: string;
  proposal: AssistantProposal | null;
  /** Set by code (not the AI) when the patient's message mentions a red-flag symptom. */
  emergency: { flags: string[]; advice: string } | null;
}

export interface BookingRequest {
  doctor_id: string;
  type: ConsultationType;
  scheduled_at: string;
  reason: string;
}
