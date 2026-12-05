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
  { path: '**', redirectTo: '' },
];
