/**
 * Tests for .chezmoi-hooks/antinote-shortcuts.py.
 *
 * Builds a fake HOME and puts stub `defaults`, `pgrep`, `osascript` and `open`
 * on PATH. They share a state dir: `prefs.json` holds the domain's plist (the
 * keyboardShortcuts blob as a JSON string), `running` marks Antinote as up,
 * `stuck` makes quit fail, and `revert` makes a relaunch restore the old blob
 * (what an iCloud prefs pull would do). Every call is logged to `calls`.
 */

import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const script = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../.chezmoi-hooks/antinote-shortcuts.py",
);

const DOMAIN = "com.chabomakers.Antinote";

const SHORTCUTS = [
  { action: "newNote", defaultKey: "N", defaultModifiersRawValue: 16, id: "A", key: "N", modifiersRawValue: 16 },
  { action: "hideShowMainWindow", defaultKey: "o", defaultModifiersRawValue: 16, id: "B", key: "", modifiersRawValue: 30 },
  { action: "globalShowApp", defaultKey: "a", defaultModifiersRawValue: 8, id: "C", key: "+", modifiersRawValue: 30 },
];

// The real interpreter: the mise shim on PATH won't run under a fake HOME.
const python = spawnSync("python3", ["-c", "import sys; print(sys.executable)"], {
  encoding: "utf8",
}).stdout.trim();

const STUB_DEFAULTS = `#!${python}
import json, os, plistlib, sys
state = os.environ["STUB_STATE"]
with open(os.path.join(state, "calls"), "a") as f:
    f.write("defaults " + " ".join(sys.argv[1:]) + "\\n")
p = os.path.join(state, "prefs.json")
prefs = json.load(open(p)) if os.path.exists(p) else {}
cmd = sys.argv[1]
if cmd == "export":
    out = {k: (v.encode() if k == "keyboardShortcuts" else v) for k, v in prefs.items()}
    sys.stdout.buffer.write(plistlib.dumps(out))
elif cmd == "write":
    _, _, key, kind, value = sys.argv[1:]
    assert kind == "-data", kind
    prefs[key] = bytes.fromhex(value).decode()
    json.dump(prefs, open(p, "w"))
else:
    sys.exit("unexpected defaults " + cmd)
`;

const STUB_PGREP = `#!/bin/sh
echo "pgrep $*" >> "$STUB_STATE/calls"
[ -e "$STUB_STATE/running" ]
`;

const STUB_OSASCRIPT = `#!/bin/sh
echo "osascript $*" >> "$STUB_STATE/calls"
[ -e "$STUB_STATE/stuck" ] || rm -f "$STUB_STATE/running"
`;

const STUB_OPEN = `#!/bin/sh
echo "open $*" >> "$STUB_STATE/calls"
touch "$STUB_STATE/running"
if [ -e "$STUB_STATE/revert" ]; then cp "$STUB_STATE/revert" "$STUB_STATE/prefs.json"; fi
`;

let home, state, env;

function stub(name, body) {
  const p = path.join(state, "bin", name);
  writeFileSync(p, body);
  chmodSync(p, 0o755);
}

function setPrefs(shortcuts, appIconPreference = "trueMenuApp") {
  writeFileSync(path.join(state, "prefs.json"), JSON.stringify({
    fontSize: "L",
    appIconPreference,
    ...(shortcuts && { keyboardShortcuts: JSON.stringify(shortcuts) }),
  }));
}

const prefs = () => JSON.parse(readFileSync(path.join(state, "prefs.json"), "utf8"));
const shortcuts = () => JSON.parse(prefs().keyboardShortcuts);
const byAction = (a) => shortcuts().find((s) => s.action === a);
const calls = () => {
  const p = path.join(state, "calls");
  return existsSync(p) ? readFileSync(p, "utf8") : "";
};
const stamp = () => path.join(home, ".local/state/dotfiles/defaults/.applied/antinote-shortcuts.json");
const prefsDir = () => path.join(home, "Library/Containers", DOMAIN, "Data/Library/Preferences");

const run = () => spawnSync(python, ["-I", script], { env, encoding: "utf8" });

beforeEach(() => {
  home = mkdtempSync(path.join(tmpdir(), "antinote-home-"));
  state = mkdtempSync(path.join(tmpdir(), "antinote-state-"));
  mkdirSync(path.join(state, "bin"));
  mkdirSync(prefsDir(), { recursive: true });
  stub("defaults", STUB_DEFAULTS);
  stub("pgrep", STUB_PGREP);
  stub("osascript", STUB_OSASCRIPT);
  stub("open", STUB_OPEN);
  env = {
    HOME: home,
    PATH: `${path.join(state, "bin")}:${process.env.PATH}`,
    STUB_STATE: state,
    ANTINOTE_SETTLE_SECONDS: "0",
    ANTINOTE_QUIT_TIMEOUT: "0.5",
  };
});

describe("antinote-shortcuts", () => {
  it("clears the global show hotkey without touching other shortcuts", () => {
    setPrefs(SHORTCUTS);
    const r = run();
    assert.equal(r.status, 0, r.stderr);
    assert.equal(byAction("globalShowApp").key, "");
    assert.deepEqual(byAction("newNote"), SHORTCUTS[0]);
    assert.deepEqual(byAction("hideShowMainWindow"), SHORTCUTS[1]);
    assert.equal(prefs().fontSize, "L");
    assert.match(r.stdout, /globalShowApp/);
    assert.ok(existsSync(stamp()));
  });

  it("keeps Antinote's compact JSON shape", () => {
    setPrefs(SHORTCUTS);
    run();
    assert.ok(!prefs().keyboardShortcuts.includes(", "));
    assert.ok(prefs().keyboardShortcuts.startsWith('[{"action":"newNote"'));
  });

  it("does nothing when the shortcuts already match", () => {
    setPrefs(SHORTCUTS.map((s) => (s.action === "globalShowApp" ? { ...s, key: "" } : s)));
    touchRunning();
    const r = run();
    assert.equal(r.status, 0, r.stderr);
    assert.equal(r.stdout, "");
    assert.doesNotMatch(calls(), /defaults write|osascript|open /);
  });

  it("writes without quitting or launching when Antinote isn't running", () => {
    setPrefs(SHORTCUTS);
    const r = run();
    assert.match(calls(), /defaults write/);
    assert.doesNotMatch(calls(), /osascript|open /);
    assert.doesNotMatch(r.stdout, /menu bar/);
  });

  it("quits Antinote, writes, relaunches and verifies", () => {
    setPrefs(SHORTCUTS);
    touchRunning();
    const r = run();
    assert.equal(r.status, 0, r.stderr);
    const log = calls();
    assert.ok(log.indexOf("osascript") < log.indexOf("defaults write"));
    assert.ok(log.indexOf("defaults write") < log.indexOf("open "));
    assert.match(log, /open -g -b com\.chabomakers\.Antinote/);
    assert.match(r.stdout, /click its menu bar icon/);
    assert.equal(byAction("globalShowApp").key, "");
  });

  it("skips the menu bar note in Pseudo Menu Bar mode", () => {
    setPrefs(SHORTCUTS, "menuOnly");
    touchRunning();
    const r = run();
    assert.equal(r.status, 0, r.stderr);
    assert.match(r.stdout, /set globalShowApp/);
    assert.doesNotMatch(r.stdout, /menu bar/);
  });

  it("fails without writing when Antinote won't quit", () => {
    setPrefs(SHORTCUTS);
    touchRunning();
    writeFileSync(path.join(state, "stuck"), "");
    const r = run();
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /quit/);
    assert.doesNotMatch(calls(), /defaults write/);
  });

  it("fails when the relaunched app puts the old shortcut back", () => {
    setPrefs(SHORTCUTS);
    touchRunning();
    writeFileSync(path.join(state, "revert"), readFileSync(path.join(state, "prefs.json")));
    const r = run();
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /globalShowApp/);
    assert.ok(!existsSync(stamp()));
  });

  it("is a silent no-op when Antinote has never run", () => {
    spawnSync("rm", ["-rf", path.join(home, "Library")]);
    const r = run();
    assert.equal(r.status, 0, r.stderr);
    assert.equal(r.stdout + r.stderr, "");
    assert.equal(calls(), "");
  });

  it("warns and skips when the container is blocked", () => {
    setPrefs(SHORTCUTS);
    chmodSync(prefsDir(), 0o000);
    try {
      const r = run();
      assert.equal(r.status, 0, r.stderr);
      assert.match(r.stderr, /Full Disk Access/);
      assert.equal(calls(), "");
    } finally {
      chmodSync(prefsDir(), 0o755);
    }
  });

  it("stays quiet when blocked but already enforced", () => {
    setPrefs(SHORTCUTS);
    assert.equal(run().status, 0);
    chmodSync(prefsDir(), 0o000);
    try {
      const r = run();
      assert.equal(r.status, 0, r.stderr);
      assert.equal(r.stderr, "");
    } finally {
      chmodSync(prefsDir(), 0o755);
    }
  });
});

function touchRunning() {
  writeFileSync(path.join(state, "running"), "");
}
