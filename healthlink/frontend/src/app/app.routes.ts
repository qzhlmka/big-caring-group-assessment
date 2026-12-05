import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: '',
    title: 'HealthLink – Consult a Doctor',
    loadComponent: () => import('./features/patient-home').then((m) => m.PatientHome),
  },
  {
    path: 'doctor',
    title: 'HealthLink – Doctor workspace',
    loadComponent: () => import('./features/doctor/doctor-home').then((m) => m.DoctorHome),
  },
  {
    path: 'nurse',
    title: 'HealthLink – Nurse review queue',
    loadComponent: () => import('./features/nurse/nurse-home').then((m) => m.NurseHome),
  },
  { path: '**', redirectTo: '' },
];
