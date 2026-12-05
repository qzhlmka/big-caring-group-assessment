import {
  ChangeDetectionStrategy, Component, ElementRef, afterNextRender, computed, effect, inject, output, signal, viewChild,
} from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { AiKey, ASSISTANT_EXAMPLES } from '../core/ai-key';
import { ApiService, errorMessage } from '../core/api.service';
import { BookingStore } from '../core/booking.store';
import { AssistantProposal } from '../core/models';
import { formatWhen } from '../core/time';
import { Icon } from '../ui/icon';

interface ChatLine {
  from: 'patient' | 'assistant' | 'system';
  text: string;
  emergency?: { flags: string[]; advice: string };
}

const GREETING = 'Hi! Tell me what\'s bothering you and I\'ll help you find a doctor and a time. ' +
  'I can\'t give medical advice, but the doctor can.';

/**
 * Booking assistant: chat with an AI agent that looks up doctors and slots and
 * proposes a booking. The patient confirms it here, through the normal booking
 * API, so red-flag triage and nurse review apply as usual.
 */
@Component({
  selector: 'hl-assistant-panel',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Icon],
  host: { '(document:keydown.escape)': 'close()' },
  styleUrls: ['./booking-panel.css', './assistant-panel.css'],
  template: `
    <div class="scrim" (click)="close()"></div>
    <section class="sheet chat-sheet" role="dialog" aria-modal="true" aria-labelledby="assistant-title">
      <header class="sheet-head">
        <div>
          <h2 id="assistant-title">Booking assistant</h2>
          <p>AI helper: finds a doctor and time with you. It never books without you.</p>
        </div>
        <button #closeBtn class="icon-btn" type="button" aria-label="Close" (click)="close()">
          <hl-icon name="x" />
        </button>
      </header>

      <ol class="chat" #chat aria-live="polite">
        @for (line of lines(); track $index) {
          <li [class]="'msg ' + line.from">
            @if (line.emergency; as e) {
              <div class="emergency" role="alert">
                <strong><hl-icon name="alert" [size]="16" /> This may need urgent care</strong>
                <p>You mentioned {{ e.flags.join(', ') }}. {{ e.advice }}</p>
                <a class="btn btn-danger" href="tel:999">Call 999</a>
              </div>
            }
            <p>{{ line.text }}</p>
          </li>
        }
        @if (sending()) {
          <li class="msg assistant typing"><p>Thinking…</p></li>
        }
      </ol>

      @if (lines().length === 1 && !sending() && ai.hasKey()) {
        <div class="samples" role="group" aria-label="Sample messages">
          <span>Try a sample:</span>
          @for (s of samples; track s) {
            <button class="sample" type="button" (click)="sendSample(s)">{{ s }}</button>
          }
        </div>
      }

      @if (proposal(); as p) {
        <div class="proposal">
          <h3>Check your booking</h3>
          <dl>
            <dt>Doctor</dt><dd>{{ p.doctor.name }} · {{ p.doctor.specialty }}</dd>
            <dt>When</dt><dd>{{ when(p.scheduled_at) }}</dd>
            <dt>Type</dt><dd>{{ p.type === 'video' ? 'Video call' : 'Chat' }}, 30 min</dd>
            <dt>Reason</dt><dd>{{ p.reason }}</dd>
          </dl>
          <div class="proposal-actions">
            <button class="btn btn-primary" type="button" [disabled]="booking()" (click)="confirm(p)">
              <hl-icon name="check" [size]="16" /> Confirm booking
            </button>
            <button class="btn btn-ghost" type="button" [disabled]="booking()" (click)="decline()">Not this one</button>
          </div>
        </div>
      }

      @if (!ai.hasKey()) {
        <p class="chat-error" role="status"><hl-icon name="info" [size]="14" />
          The assistant needs a Claude API key.
          <button class="link-btn" type="button" (click)="openSettings()">Add one in AI settings</button></p>
      } @else if (error(); as e) {
        <p class="chat-error" role="alert"><hl-icon name="info" [size]="14" /> {{ e }}
          @if (keyProblem()) {
            <button class="link-btn" type="button" (click)="openSettings()">Open AI settings</button>
          }
        </p>
      }

      <form class="composer" (submit)="send($event)">
        <label class="sr-only" for="assistant-input">Message</label>
        <textarea id="assistant-input" #input rows="2" maxlength="1000"
                  placeholder="e.g. My daughter has had a fever since last night"
                  [value]="draft()" (input)="draft.set($any($event.target).value)"
                  (keydown.enter)="enter($event)"></textarea>
        <button class="btn btn-primary" type="submit" [disabled]="sending() || !draft().trim()">Send</button>
      </form>
    </section>
  `,
})
export class AssistantPanel {
  private api = inject(ApiService);
  private store = inject(BookingStore);
  protected readonly ai = inject(AiKey);

  readonly closed = output<void>();

  protected readonly lines = signal<ChatLine[]>([{ from: 'assistant', text: GREETING }]);
  protected readonly draft = signal('');
  protected readonly sending = signal(false);
  protected readonly booking = signal(false);
  protected readonly error = signal<string | null>(null);
  /** The last error was about the API key, so point to AI settings. */
  protected readonly keyProblem = computed(() => /API key/.test(this.error() ?? ''));
  protected readonly proposal = signal<AssistantProposal | null>(null);
  private conversationId: string | null = null;

  protected readonly when = formatWhen;
  protected readonly samples = ASSISTANT_EXAMPLES;
  private chat = viewChild<ElementRef<HTMLElement>>('chat');
  private input = viewChild<ElementRef<HTMLTextAreaElement>>('input');
  private returnFocusTo = document.activeElement as HTMLElement | null;

  constructor() {
    afterNextRender(() => this.input()?.nativeElement.focus());
    // Keep the newest message in view.
    effect(() => {
      this.lines(); this.sending(); this.proposal();
      queueMicrotask(() => {
        const el = this.chat()?.nativeElement;
        if (el) el.scrollTop = el.scrollHeight;
      });
    });
  }

  protected enter(e: Event): void {
    const k = e as KeyboardEvent;
    if (!k.shiftKey) { k.preventDefault(); this.send(); }
  }

  protected async send(e?: Event): Promise<void> {
    e?.preventDefault();
    const text = this.draft().trim();
    if (!text || this.sending()) return;
    this.error.set(null);
    this.draft.set('');
    this.lines.update((l) => [...l, { from: 'patient', text }]);
    this.sending.set(true);
    try {
      const r = await firstValueFrom(this.api.askAssistant(text, this.conversationId));
      this.conversationId = r.conversation_id;
      this.lines.update((l) => [...l, { from: 'assistant', text: r.reply, emergency: r.emergency ?? undefined }]);
      if (r.proposal) this.proposal.set(r.proposal);
    } catch (err) {
      this.error.set(errorMessage(err));
      this.draft.set(text); // let them retry without retyping
      this.lines.update((l) => l.slice(0, -1));
    } finally {
      this.sending.set(false);
      this.input()?.nativeElement.focus();
    }
  }

  protected async confirm(p: AssistantProposal): Promise<void> {
    this.booking.set(true);
    this.error.set(null);
    try {
      const c = await firstValueFrom(this.api.book({
        doctor_id: p.doctor.id, type: p.type, scheduled_at: p.scheduled_at, reason: p.reason,
      }));
      this.proposal.set(null);
      const held = c.status === 'needs_review';
      this.lines.update((l) => [...l, {
        from: 'system',
        text: held
          ? `Sent for nurse review: ${p.doctor.name}, ${formatWhen(c.scheduled_at)}. A nurse will check it before it's confirmed. If this is an emergency, call 999 now.`
          : `Booked: ${p.type === 'video' ? 'video call' : 'chat'} with ${p.doctor.name}, ${formatWhen(c.scheduled_at)}. It's in My Consultations.`,
      }]);
      this.store.justBookedId.set(c.id);
      await Promise.all([this.store.loadConsultations(), this.store.loadDoctors()]);
    } catch (err) {
      this.error.set(errorMessage(err));
    } finally {
      this.booking.set(false);
    }
  }

  protected decline(): void {
    this.proposal.set(null);
    this.draft.set('That isn\'t quite right: ');
    this.input()?.nativeElement.focus();
  }

  protected sendSample(text: string): void {
    this.draft.set(text);
    void this.send();
  }

  /** AI settings opens on top of the chat, which keeps its conversation. */
  protected openSettings(): void {
    this.ai.settingsOpen.set(true);
  }

  close(): void {
    if (this.ai.settingsOpen()) return; // Escape closes the settings sheet on top first.
    this.closed.emit();
    this.returnFocusTo?.focus();
  }
}
