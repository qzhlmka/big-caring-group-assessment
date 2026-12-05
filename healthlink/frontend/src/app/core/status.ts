import { ConsultationStatus } from './models';

const LABELS: Record<ConsultationStatus, string> = {
  scheduled: 'Scheduled',
  completed: 'Completed',
  needs_review: 'Awaiting nurse review',
  redirected: 'Referred to emergency care',
};

export const statusLabel = (s: ConsultationStatus): string => LABELS[s] ?? s;
export const statusClass = (s: ConsultationStatus): string => `badge badge-${s.replace('_', '-')}`;
