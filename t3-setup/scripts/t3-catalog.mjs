// Read the workspace catalogs used by T3's composer on this machine.
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { join } from "node:path";

const [base, cwd] = process.argv.slice(2);
const drivers = new Set(["codex", "cursor", "antigravity", "muse"]);
class CatalogError extends Error {}

function cli(...args) {
  return execFileSync("t3", [...args, "--base-dir", base], {
    encoding: "utf8", timeout: 12000, stdio: ["ignore", "pipe", "pipe"],
  });
}

async function catalog() {
  const runtime = JSON.parse(await readFile(join(base, "userdata", "server-runtime.json"), "utf8"));
  const origin = new URL(runtime.origin);
  if (!["127.0.0.1", "[::1]", "localhost"].includes(origin.hostname)) {
    throw new CatalogError("Run the check on the host serving T3 over loopback.");
  }
  const session = JSON.parse(cli("auth", "session", "issue", "--scope", "orchestration:read",
    "--ttl", "2m", "--label", "my-skills catalog check", "--json"));
  let socket;
  try {
    const ticket = await fetch(new URL("/api/auth/websocket-ticket", origin), {
      method: "POST", headers: { Authorization: `Bearer ${session.token}` },
      redirect: "error", signal: AbortSignal.timeout(5000),
    });
    if (!ticket.ok) throw new CatalogError(`T3 ticket request returned ${ticket.status}.`);
    const address = new URL("/ws", origin);
    address.protocol = origin.protocol === "https:" ? "wss:" : "ws:";
    address.search = new URLSearchParams({ orchestrationProtocol: "2", wsTicket: (await ticket.json()).ticket });
    socket = new WebSocket(address);
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new CatalogError("T3 connection timed out.")), 5000);
      socket.onopen = () => { clearTimeout(timer); resolve(); };
      socket.onerror = () => { clearTimeout(timer); reject(new CatalogError("T3 connection failed.")); };
    });
    let sequence = 0;
    function workspaceCatalog(instanceId) {
      const id = String(++sequence);
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new CatalogError(`T3 catalog timed out for ${instanceId}.`)), 12000);
        socket.onmessage = ({ data }) => {
          let value;
          try {
            value = JSON.parse(data);
          } catch {
            clearTimeout(timer);
            reject(new CatalogError("T3 sent an unreadable catalog response."));
            return;
          }
          for (const reply of Array.isArray(value) ? value : [value]) {
            if (reply._tag === "Ping") socket.send(JSON.stringify({ _tag: "Pong" }));
            if (reply._tag !== "Exit" || reply.requestId !== id) continue;
            clearTimeout(timer);
            if (reply.exit._tag === "Success") resolve(reply.exit.value.providers);
            else reject(new CatalogError(`T3 could not read the catalog for ${instanceId}.`));
          }
        };
        socket.onclose = () => { clearTimeout(timer); reject(new CatalogError("T3 closed the connection.")); };
        socket.send(JSON.stringify({
          _tag: "Request", id, tag: "server.refreshProviders",
          payload: { instanceId, cwd, fresh: true, refreshModels: true }, headers: [],
        }));
      });
    }

    const initial = await workspaceCatalog("codex");
    const catalogs = [];
    for (const instance of initial.filter(item => drivers.has(item.driver))) {
      const providers = instance.instanceId === "codex" || !instance.enabled
        ? initial : await workspaceCatalog(instance.instanceId);
      const status = providers.find(item => item.instanceId === instance.instanceId);
      const scoped = status.workspaceSnapshots?.find(item => item.cwd === cwd);
      const view = scoped ?? status;
      catalogs.push({
        driver: status.driver, instanceId: status.instanceId, enabled: status.enabled,
        workspace: Boolean(scoped), pending: Boolean(view.slashCommandsPending),
        skills: (view.skills ?? []).map(({ name, enabled, userInvocable, path }) => ({ name, enabled, userInvocable, path })),
        slashCommands: (view.slashCommands ?? []).map(({ name }) => ({ name })),
      });
    }
    return catalogs;
  } finally {
    try {
      socket?.close();
    } finally {
      cli("auth", "session", "revoke", session.sessionId);
    }
  }
}

try {
  console.log(JSON.stringify(await catalog()));
} catch (error) {
  // CLI errors can contain its captured output. Keep credentials out of diagnostics.
  console.error(error instanceof CatalogError ? error.message : "T3 CLI session or workspace catalog unavailable.");
  process.exitCode = 1;
}
