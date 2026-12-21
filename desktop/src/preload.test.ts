import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

/**
 * Loads the COMPILED preload (dist/preload.js) with an `electron` stub and
 * inspects the actual object handed to contextBridge — the exact surface the
 * renderer gets (audit AUD-SEC-001).
 */
test("renderer bridge exposes only request() and never returns the token", async () => {
  const TOKEN = "unit-test-secret-token";
  const captured: { name: string; api: Record<string, unknown> }[] = [];

  const electronStub = {
    contextBridge: {
      exposeInMainWorld: (name: string, api: Record<string, unknown>) => {
        captured.push({ name, api });
      },
    },
    ipcRenderer: {
      invoke: async (channel: string) => {
        assert.equal(channel, "cai:get-backend-info");
        return {
          port: 8420,
          baseUrl: "http://127.0.0.1:8420",
          ready: true,
          token: TOKEN,
        };
      },
    },
  };

  const ModuleCtor = require("node:module") as {
    _load: (request: string, parent: unknown, isMain: boolean) => unknown;
  };
  const originalLoad = ModuleCtor._load;
  ModuleCtor._load = (request: string, parent: unknown, isMain: boolean) =>
    request === "electron" ? electronStub : originalLoad(request, parent, isMain);

  const originalFetch = globalThis.fetch;
  const seenTokens: (string | null)[] = [];
  globalThis.fetch = (async (_input: unknown, init?: RequestInit) => {
    seenTokens.push(new Headers(init?.headers).get("X-Session-Token"));
    return new Response(JSON.stringify({ status: "ok" }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof globalThis.fetch;

  try {
    const preloadPath = require.resolve("./preload");
    delete require.cache[preloadPath];
    require(preloadPath);

    // Exactly one exposed API object with exactly one method.
    assert.equal(captured.length, 1);
    assert.equal(captured[0].name, "caiApi");
    const api = captured[0].api;
    assert.deepEqual(Object.keys(api), ["request"]);
    assert.ok(!("getBackendInfo" in api), "getBackendInfo must not be exposed");
    assert.ok(!("token" in api), "token must not be a bridge property");

    // The existing UI call path still works (regression: UI API keeps
    // working) — invoked while the fetch stub is still installed.
    const request = api.request as (p: string) => Promise<unknown>;
    const result = (await request("/api/health")) as {
      status: number;
      ok: boolean;
      body: unknown;
    };
    // Token is added ONLY to the outgoing local API request header...
    assert.deepEqual(seenTokens, [TOKEN]);
    // ...and never appears in the renderer-visible result.
    assert.deepEqual(result, { status: 200, ok: true, body: { status: "ok" } });
    assert.ok(
      !JSON.stringify(result).includes(TOKEN),
      "token leaked into renderer-visible result",
    );
  } finally {
    ModuleCtor._load = originalLoad;
    globalThis.fetch = originalFetch;
  }
});

test("preload source does not expose secrets (static)", () => {
  const src = readFileSync(path.join(__dirname, "..", "src", "preload.ts"), "utf8");
  const exposed = src.slice(src.indexOf("exposeInMainWorld"));
  assert.ok(exposed.includes("request"), "request must stay exposed");
  assert.ok(!exposed.includes("getBackendInfo"), "getBackendInfo in exposed block");
  assert.ok(!exposed.includes("token"), "token in exposed block");
});
