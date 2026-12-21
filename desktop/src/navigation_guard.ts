/**
 * Exact-origin navigation allowlist for the Electron window (spec section 09).
 *
 * Audit AUD-SEC-002: a `url.startsWith(base)` check accepts e.g.
 * `http://127.0.0.1:8420@attacker.example/` because the prefix matches even
 * though the real hostname is `attacker.example`. This guard parses the URL
 * and compares scheme/host/port exactly via `URL.origin`, and rejects
 * userinfo entirely.
 *
 * Pure module: unit-tested without Electron (navigation_guard.test.ts).
 */

export interface NavigationAllowOptions {
  /** Exact allowed origins, e.g. "http://127.0.0.1:5173". */
  allowedOrigins: readonly string[];
}

/** Returns true only when `rawUrl` is exactly one of the allowed origins. */
export function isNavigationAllowed(
  rawUrl: string,
  options: NavigationAllowOptions,
): boolean {
  let url: URL;
  try {
    url = new URL(rawUrl);
  } catch {
    return false; // malformed URL — deny
  }
  // Userinfo (user:pass@host) is never legitimate for our local origins and
  // is the classic prefix-check bypass — deny outright.
  if (url.username !== "" || url.password !== "") {
    return false;
  }
  // Exact origin match: scheme + host + port must all be equal.
  return options.allowedOrigins.includes(url.origin);
}

/** Default origins for dev (Vite) and loopback backend. */
export function defaultAllowedOrigins(backendOrigin: string): string[] {
  return [
    backendOrigin, // http://127.0.0.1:8420
    "http://localhost:8420",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
  ];
}
