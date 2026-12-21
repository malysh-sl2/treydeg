/**
 * Supervised-restart policy for the Python backend child process.
 *
 * Audit AUD-DESKTOP-001: a crashed backend was never restarted. This policy
 * bounds the retry loop: exponential backoff (base, 2x, 4x ... capped) up to
 * `maxAttempts` restarts; after that it reports "give-up" so the main process
 * can surface an explicit recoverable error instead of looping forever.
 *
 * Pure module: unit-tested without Electron (restart_policy.test.ts).
 */

export interface RestartPolicyOptions {
  /** Maximum number of restart attempts per stable run (default 5). */
  maxAttempts?: number;
  /** Delay before the first restart, ms (default 1000). */
  baseDelayMs?: number;
  /** Upper bound for a single restart delay, ms (default 30000). */
  maxDelayMs?: number;
}

export type RestartDecision =
  | { action: "restart"; delayMs: number; attempt: number }
  | { action: "give-up"; attempts: number };

export class RestartPolicy {
  private readonly maxAttempts: number;
  private readonly baseDelayMs: number;
  private readonly maxDelayMs: number;
  private attempts = 0;

  constructor(options: RestartPolicyOptions = {}) {
    this.maxAttempts = options.maxAttempts ?? 5;
    this.baseDelayMs = options.baseDelayMs ?? 1000;
    this.maxDelayMs = options.maxDelayMs ?? 30000;
  }

  /** Number of restart attempts used since the last reset. */
  get attemptsUsed(): number {
    return this.attempts;
  }

  /** Call after the backend proved stable: a fresh crash budget starts. */
  recordSuccess(): void {
    this.attempts = 0;
  }

  /** Decide what to do after the backend process exited unexpectedly. */
  recordExit(): RestartDecision {
    this.attempts += 1;
    if (this.attempts > this.maxAttempts) {
      return { action: "give-up", attempts: this.maxAttempts };
    }
    const delayMs = Math.min(
      this.maxDelayMs,
      this.baseDelayMs * 2 ** (this.attempts - 1),
    );
    return { action: "restart", delayMs, attempt: this.attempts };
  }

  /** Manual reset (e.g. user pressed "Restart backend" after give-up). */
  reset(): void {
    this.attempts = 0;
  }
}
