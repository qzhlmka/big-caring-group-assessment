import { HttpClient, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { errorMessage } from './api.service';

export interface AiStatus {
  model: string;
  /** The server has the Anthropic SDK installed (Python 3.10+). */
  sdk: boolean;
  /** The server has its own Claude key, so testers don't need one. */
  server_key: boolean;
  assistant: boolean;
  triage: boolean;
}

const STORAGE_KEY = 'healthlink.claudeApiKey';

/** Messages a tester can send the booking assistant with one click. */
export const ASSISTANT_EXAMPLES = [
  'My daughter has had a fever since last night',
  'I have an itchy rash on my arm and want it checked this evening',
  'Chest pain and short of breath since this morning',
];

/** A reason the keyword check misses but the AI second opinion should flag. */
export const TRIAGE_EXAMPLE = 'Feels like an elephant is sitting on my chest, and my left arm aches';
export const KEY_HEADER = 'X-Anthropic-Key';

/**
 * A Claude API key the tester pastes in AI settings, to try the AI features on
 * a server that has none of its own. Kept in this tab's sessionStorage (gone
 * when the tab closes) and sent only with AI requests; see aiKeyInterceptor.
 */
@Injectable({ providedIn: 'root' })
export class AiKey {
  private http = inject(HttpClient);

  readonly key = signal<string | null>(read());
  readonly status = signal<AiStatus | null>(null);
  readonly settingsOpen = signal(false);
  /** Set by AI settings' "Open the assistant"; the patient page opens the chat and clears it. */
  readonly openAssistant = signal(false);

  /** Whether an AI request would have a key to use: the tester's or the server's. */
  readonly hasKey = computed(() => !!this.key() || !!this.status()?.server_key);

  async loadStatus(): Promise<void> {
    try {
      this.status.set(await firstValueFrom(this.http.get<AiStatus>('api/ai')));
    } catch { /* AI settings show "unknown" */ }
  }

  save(key: string): void {
    const k = key.trim();
    this.key.set(k || null);
    try {
      if (k) sessionStorage.setItem(STORAGE_KEY, k); else sessionStorage.removeItem(STORAGE_KEY);
    } catch { /* storage blocked: the key still works until the page reloads */ }
  }

  clear(): void {
    this.save('');
  }

  /** Checks the key (or the server's) with Claude without spending tokens. Returns an error sentence or null. */
  async test(): Promise<string | null> {
    try {
      await firstValueFrom(this.http.post('api/ai/test', {}, { headers: { 'X-Requested-With': 'healthlink' } }));
      return null;
    } catch (e) {
      return errorMessage(e);
    }
  }
}

function read(): string | null {
  try {
    return sessionStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

/** Requests that may use Claude: the assistant, the key check, and booking (AI triage). */
function usesAi(method: string, url: string): boolean {
  return /(^|\/)api\/(assistant|ai\/test)$/.test(url) || (method === 'POST' && /(^|\/)api\/consultations$/.test(url));
}

/** Adds the tester's key to AI requests only; every other request goes without it. */
export const aiKeyInterceptor: HttpInterceptorFn = (req, next) => {
  const key = inject(AiKey).key();
  if (!key || !usesAi(req.method, req.url)) return next(req);
  return next(req.clone({ setHeaders: { [KEY_HEADER]: key } }));
};
