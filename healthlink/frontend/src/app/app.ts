import { ChangeDetectionStrategy, Component, OnInit, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';

import { AiKey } from './core/ai-key';
import { BookingStore } from './core/booking.store';
import { Toast } from './core/toast';
import { AiSettings } from './features/ai-settings';
import { Icon } from './ui/icon';

@Component({
  selector: 'app-root',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterOutlet, RouterLink, RouterLinkActive, Icon, AiSettings],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App implements OnInit {
  protected readonly store = inject(BookingStore);
  protected readonly toast = inject(Toast);
  protected readonly ai = inject(AiKey);
  private router = inject(Router);

  private url = toSignal(
    this.router.events.pipe(filter((e) => e instanceof NavigationEnd), map((e) => e.urlAfterRedirects)),
    { initialValue: this.router.url },
  );
  protected readonly isDoctorView = computed(() => this.url().startsWith('/doctor'));

  /** Who the header shows as signed in, depending on the view. */
  protected readonly user = computed(() => {
    if (this.isDoctorView()) {
      const s = this.store.doctors();
      const d = s.status === 'ready' ? s.data.find((x) => x.id === this.store.actingDoctorId()) : undefined;
      if (!d) return null;
      const initials = d.name.replace(/^Dr\.?\s+/, '').split(' ').map((p) => p[0]).join('').slice(0, 2);
      return { initials, name: d.name, role: d.specialty };
    }
    const p = this.store.patient();
    return p ? { initials: p.initials, name: p.name.split(' ')[0], role: p.role } : null;
  });

  ngOnInit(): void {
    this.store.init();
    this.store.loadDoctors();
    void this.ai.loadStatus();
  }
}
