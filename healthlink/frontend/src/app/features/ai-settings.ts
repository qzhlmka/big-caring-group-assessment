import { ChangeDetectionStrategy, Component, afterNextRender, ElementRef, inject, signal, viewChild } from '@angular/core';
import { Router } from '@angular/router';

import { AiKey, TRIAGE_EXAMPLE } from '../core/ai-key';
import { Icon } from '../ui/icon';

/** Where a tester pastes their own Claude API key to try the AI features. */
@Component({
  selector: 'hl-ai-settings',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Icon],
  host: { '(document:keydown.escape)': 'close()' },
  styleUrls: ['./booking-panel.css', './ai-settings.css'],
  template: `
    <div class="scrim" (click)="close()"></div>
    <section class="sheet" role="dialog" aria-modal="true" aria-labelledby="ai-title">
      <header class="sheet-head">
        <div>
          <h2 id="ai-title">AI settings</h2>
          <p>Use your own Claude API key to try HealthLink's AI features.</p>
        </div>
        <button class="icon-btn" type="button" aria-label="Close" (click)="close()"><hl-icon name="x" /></button>
      </header>

      @if (ai.status(); as s) {
        @if (!s.sdk) {
          <p class="note warn"><hl-icon name="alert" [size]="15" /> The server can't use AI: it needs Python 3.10+ with
            the <code>anthropic</code> package. The rest of HealthLink works without it.</p>
        } @else {
          <p class="note"><hl-icon name="info" [size]="15" />
            @if (s.server_key) { This server has its own Claude key, so a key here is optional. Yours is used instead if you add one. }
            @else { This server has no Claude key of its own, so add yours to turn the AI features on. }
          </p>
        }
      }

      <form (submit)="saveAndTest($event)">
        <label for="ai-key">Claude API key</label>
        <input #input id="ai-key" type="password" autocomplete="off" spellcheck="false" placeholder="sk-ant-…"
               [value]="draft()" (input)="draft.set($any($event.target).value); result.set(null)" />
        <p class="hint">Get one at console.anthropic.com → API keys. Model used: <code>{{ ai.status()?.model ?? 'claude-opus-5-5' }}</code></p>

        @if (result(); as r) {
          <p class="result" [class.ok]="r.ok" role="status">
            <hl-icon [name]="r.ok ? 'check' : 'alert'" [size]="15" /> {{ r.text }}
          </p>
        }

        <div class="actions">
          <button class="btn btn-primary" type="submit" [disabled]="testing() || !draft().trim()">
            {{ testing() ? 'Checking…' : 'Save and test' }}
          </button>
          @if (ai.key()) {
            <button class="btn btn-ghost" type="button" (click)="remove()">Remove key</button>
          }
        </div>
      </form>

      <section class="howto" aria-labelledby="howto-title">
        <h3 id="howto-title">How to try it</h3>
        @if (!ai.hasKey()) { <p class="howto-lock">Add a working key above first.</p> }
        <ol>
          <li>
            <strong>Booking assistant</strong>
            <span>Chat about a problem; it finds a doctor and a time and asks you to confirm. It never books by itself.</span>
            <span class="steps">Patient view → <em>Not sure who to see? Ask the assistant</em> → pick a sample message
              or type your own → <em>Confirm booking</em>.</span>
            <button class="btn btn-ghost" type="button" [disabled]="!ai.hasKey()" (click)="tryAssistant()">
              <hl-icon name="chat" [size]="15" /> Open the assistant</button>
          </li>
          <li>
            <strong>Triage second opinion</strong>
            <span>When a booking is made, Claude reads the reason for emergency signs the keyword list misses.</span>
            <span class="steps">Patient view → <em>Book Consultation</em> with any doctor → under Reason for visit,
              press <em>Use the AI test example</em> (“{{ triageExample }}”) → book. It's held with
              <em>Call 999</em> advice. Then Nurse view → the booking is in the review queue with
              <em>Raised by the AI check</em> and Claude's reason; clear it or refer the patient.</span>
          </li>
        </ol>
      </section>

      <p class="privacy">
        <hl-icon name="lock" [size]="14" />
        Your key stays in this browser tab and is forgotten when you close it. It's sent to this HealthLink server
        only with AI requests; the server uses it for that request and doesn't save or log it. Whoever runs the
        server could still see it, so use a key you can revoke, and remove it when you're done.
      </p>
    </section>
  `,
})
export class AiSettings {
  protected readonly ai = inject(AiKey);
  protected readonly draft = signal(this.ai.key() ?? '');
  protected readonly testing = signal(false);
  protected readonly result = signal<{ ok: boolean; text: string } | null>(null);
  private input = viewChild<ElementRef<HTMLInputElement>>('input');
  private returnFocusTo = document.activeElement as HTMLElement | null;
  private router = inject(Router);
  protected readonly triageExample = TRIAGE_EXAMPLE;

  constructor() {
    afterNextRender(() => this.input()?.nativeElement.focus());
    void this.ai.loadStatus();
  }

  protected async saveAndTest(e: Event): Promise<void> {
    e.preventDefault();
    const previous = this.ai.key();
    this.ai.save(this.draft());
    this.testing.set(true);
    const error = await this.ai.test();
    this.testing.set(false);
    if (error) {
      this.ai.save(previous ?? ''); // keep only a key that works
      this.result.set({ ok: false, text: error + (previous ? ' Your earlier key is still in use.' : ' The key was not saved.') });
    } else {
      this.result.set({ ok: true, text: 'Key works. The AI features will use it in this tab.' });
    }
  }

  /** Close settings and open the booking assistant on the patient page. */
  protected async tryAssistant(): Promise<void> {
    this.returnFocusTo = null; // focus moves into the chat instead
    this.close();
    if (this.router.url.startsWith('/doctor') || this.router.url.startsWith('/nurse')) await this.router.navigateByUrl('/');
    this.ai.openAssistant.set(true);
  }

  protected remove(): void {
    this.ai.clear();
    this.draft.set('');
    this.result.set({ ok: true, text: 'Key removed from this tab.' });
  }

  close(): void {
    this.ai.settingsOpen.set(false);
    this.returnFocusTo?.focus();
  }
}
