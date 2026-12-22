import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import { defaultAllowedOrigins, isNavigationAllowed } from "./navigation_guard";

const opts = { allowedOrigins: defaultAllowedOrigins("http://127.0.0.1:8420") };

test("allows exact local origins", () => {
  assert.equal(isNavigationAllowed("http://127.0.0.1:8420/api/x", opts), true);
  assert.equal(isNavigationAllowed("http://127.0.0.1:8420/", opts), true);
  assert.equal(isNavigationAllowed("http://127.0.0.1:5173/", opts), true);
  assert.equal(isNavigationAllowed("http://localhost:5173/some/route", opts), true);
  assert.equal(isNavigationAllowed("http://localhost:8420/", opts), true);
});

test("rejects the userinfo prefix bypass (AUD-SEC-002)", () => {
  // NOTE: url.startsWith("http://127.0.0.1:8420") is TRUE for this URL, but
  // the actual hostname is attacker.example — it must be denied.
  assert.equal(isNavigationAllowed("http://127.0.0.1:8420@attacker.example/", opts), false);
  assert.equal(isNavigationAllowed("http://user:pass@127.0.0.1:8420/", opts), false);
});

test("rejects lookalike hostnames", () => {
  assert.equal(isNavigationAllowed("http://127.0.0.1:8420.evil.com/", opts), false);
  assert.equal(isNavigationAllowed("http://127.0.0.1.evil.com:8420/", opts), false);
  assert.equal(isNavigationAllowed("http://evil.com/?next=http://127.0.0.1:8420", opts), false);
  assert.equal(isNavigationAllowed("http://attacker.example/http://127.0.0.1:8420", opts), false);
});

test("rejects other ports and schemes", () => {
  assert.equal(isNavigationAllowed("http://127.0.0.1:8421/", opts), false);
  assert.equal(isNavigationAllowed("http://127.0.0.1:5174/", opts), false);
  assert.equal(isNavigationAllowed("https://127.0.0.1:8420/", opts), false);
  assert.equal(isNavigationAllowed("https://attacker.example/", opts), false);
});

test("rejects malformed, empty and non-http URLs", () => {
  assert.equal(isNavigationAllowed("not a url", opts), false);
  assert.equal(isNavigationAllowed("", opts), false);
  assert.equal(isNavigationAllowed("file:///etc/passwd", opts), false);
  // file:/data: must be denied by the guard — the programmatic
  // loadFile()/loadURL() fallbacks in main.ts are safe precisely because
  // they do NOT emit will-navigate; anything else is blocked (P-02).
  assert.equal(isNavigationAllowed("file:///C:/Windows/System32/calc.exe", opts), false);
  assert.equal(isNavigationAllowed("data:text/html,<script>alert(1)</script>", opts), false);
});

test("main.ts wires the guard instead of prefix checks (static)", () => {
  const src = readFileSync(path.join(__dirname, "..", "src", "main.ts"), "utf8");
  assert.ok(src.includes("isNavigationAllowed("), "main.ts must use the guard");
  assert.ok(!src.includes("url.startsWith(base)"), "prefix check must be gone");
});

test("main.ts hardening (AUD-17): devTools opt-in, no openExternal (static)", () => {
  const src = readFileSync(path.join(__dirname, "..", "src", "main.ts"), "utf8");
  assert.ok(
    src.includes("CAI_DEVTOOLS"),
    "devTools must be gated behind the CAI_DEVTOOLS env var",
  );
  assert.ok(
    !src.includes("shell.openExternal"),
    "openExternal must be gone — all window-open requests are denied",
  );
});
