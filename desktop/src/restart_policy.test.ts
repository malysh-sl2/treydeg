import assert from "node:assert/strict";
import test from "node:test";
import { RestartPolicy } from "./restart_policy";

test("restart delays grow exponentially", () => {
  const policy = new RestartPolicy({ maxAttempts: 5, baseDelayMs: 1000, maxDelayMs: 30000 });
  const delays: number[] = [];
  for (let i = 0; i < 5; i++) {
    const decision = policy.recordExit();
    assert.equal(decision.action, "restart");
    if (decision.action === "restart") {
      assert.equal(decision.attempt, i + 1);
      delays.push(decision.delayMs);
    }
  }
  assert.deepEqual(delays, [1000, 2000, 4000, 8000, 16000]);
});

test("gives up after maxAttempts — no infinite restart loop (AUD-DESKTOP-001)", () => {
  const policy = new RestartPolicy({ maxAttempts: 3, baseDelayMs: 10, maxDelayMs: 100 });
  assert.equal(policy.recordExit().action, "restart");
  assert.equal(policy.recordExit().action, "restart");
  assert.equal(policy.recordExit().action, "restart");
  const decision = policy.recordExit();
  assert.equal(decision.action, "give-up");
  if (decision.action === "give-up") {
    assert.equal(decision.attempts, 3);
  }
});

test("a single delay never exceeds maxDelayMs", () => {
  const policy = new RestartPolicy({ maxAttempts: 10, baseDelayMs: 1000, maxDelayMs: 5000 });
  const seen: number[] = [];
  for (let i = 0; i < 8; i++) {
    const decision = policy.recordExit();
    if (decision.action === "restart") seen.push(decision.delayMs);
  }
  assert.equal(seen[0], 1000);
  assert.ok(seen.every((delay) => delay <= 5000));
  assert.equal(Math.max(...seen), 5000);
});

test("recordSuccess resets the retry budget after a stable run", () => {
  const policy = new RestartPolicy({ maxAttempts: 2, baseDelayMs: 1, maxDelayMs: 10 });
  policy.recordExit();
  policy.recordExit();
  policy.recordSuccess();
  assert.equal(policy.attemptsUsed, 0);
  assert.equal(policy.recordExit().action, "restart");
});

test("manual reset restores retries after give-up", () => {
  const policy = new RestartPolicy({ maxAttempts: 1, baseDelayMs: 1, maxDelayMs: 10 });
  policy.recordExit();
  policy.recordExit();
  assert.equal(policy.recordExit().action, "give-up");
  policy.reset();
  assert.equal(policy.attemptsUsed, 0);
  assert.equal(policy.recordExit().action, "restart");
});
