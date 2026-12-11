const assert = require("node:assert/strict");
const childProcess = require("node:child_process");
const { syncBuiltinESMExports } = require("node:module");

// Keep the catalog client on the fixture's transport and out of the host's T3 session.
childProcess.execFileSync = (command, args) => {
  assert.equal(command, "t3");
  assert.deepEqual(args.slice(0, 2), ["auth", "session"]);
  if (args[2] === "issue") return JSON.stringify({ token: "fixture", sessionId: "fixture" });
  assert.equal(args[2], "revoke");
  return "";
};
syncBuiltinESMExports();
globalThis.fetch = async () => ({ ok: true, json: async () => ({ ticket: "fixture" }) });

globalThis.WebSocket = class {
  constructor() { queueMicrotask(() => this.onopen()); }
  close() {}

  send(message) {
    const { id, tag, payload } = JSON.parse(message);
    assert.equal(tag, "server.refreshProviders");
    const cwd = process.argv[3];
    const providers = ["codex", "cursor"].map(instanceId => {
      const refreshed = payload.instanceId === instanceId && payload.cwd === cwd
        && payload.fresh === true && payload.refreshModels === true;
      const name = refreshed ? "java-format" : "cc-java-format";
      return {
        instanceId, driver: instanceId, enabled: true,
        workspaceSnapshots: [{ cwd, skills: [{ name }] }],
      };
    });
    const reply = { _tag: "Exit", requestId: id, exit: { _tag: "Success", value: { providers } } };
    queueMicrotask(() => this.onmessage({ data: JSON.stringify(reply) }));
  }
};
