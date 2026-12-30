/**
 * Tests for .chezmoi-hooks/defaults-sync.py.
 *
 * Builds a fake HOME and source dir, and puts a stub `defaults` on PATH that
 * logs its arguments and exports an empty plist (what the real one prints, with
 * exit 0, for a domain it isn't allowed to read). A sandboxed app's container
 * whose Preferences dir can't be listed stands in for macOS App Data
 * protection, which blocks a process without access from another app's
 * container.
 */

import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const script = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../.chezmoi-hooks/defaults-sync.py",
);

const DOMAIN = "com.example.Sandboxed";
const SOURCE = `domain = "${DOMAIN}"

[values]
# a comment
"Enabled" = true
"Threshold" = 50.0
`;

let home, src, calls, env;

function run(cmd) {
  const r = spawnSync("python3", ["-I", script, cmd], { env, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  return r;
}

const target = () => path.join(home, ".local/state/dotfiles/defaults/app.toml");
const applied = () => path.join(home, ".local/state/dotfiles/defaults/.applied/app.json");
const replaced = () => path.join(home, ".local/state/dotfiles/replaced/defaults");
// What chezmoi apply does between the snapshot hook and the run_after script.
const deploy = () => writeFileSync(target(), SOURCE);
const loggedCalls = () => (existsSync(calls) ? readFileSync(calls, "utf8") : "");

// The app is sandboxed: it has a container. `blocked` makes its Preferences
// unlistable, like App Data protection does.
function container({ blocked }) {
  const prefs = path.join(home, "Library/Containers", DOMAIN, "Data/Library/Preferences");
  mkdirSync(prefs, { recursive: true });
  if (blocked) chmodSync(prefs, 0o000);
}

beforeEach(() => {
  const root = mkdtempSync(path.join(tmpdir(), "defaults-sync-"));
  home = path.join(root, "home");
  src = path.join(root, "src");
  const bin = path.join(root, "bin");
  calls = path.join(root, "calls.log");
  mkdirSync(path.join(src, "dot_local/state/dotfiles/defaults"), { recursive: true });
  mkdirSync(bin);
  writeFileSync(path.join(src, "dot_local/state/dotfiles/defaults/app.toml"), SOURCE);
  writeFileSync(
    path.join(bin, "defaults"),
    `#!/bin/sh
echo "$*" >> "${calls}"
if [ "$1" = export ]; then
  printf '<?xml version="1.0" encoding="UTF-8"?>\\n<plist version="1.0">\\n<dict/>\\n</plist>\\n'
fi
`,
  );
  chmodSync(path.join(bin, "defaults"), 0o755);
  env = {
    PATH: `${bin}:/usr/bin:/bin`,
    CHEZMOI_DEST_DIR: home,
    CHEZMOI_SOURCE_DIR: src,
  };
});

describe("snapshot", () => {
  it("shows a readable domain's missing keys as unset", () => {
    container({ blocked: false });
    run("snapshot");
    const text = readFileSync(target(), "utf8");
    assert.match(text, /"Enabled" = \{ unset = true \}/);
    assert.match(text, /"Threshold" = \{ unset = true \}/);
  });

  it("doesn't read a blocked container as all unset", () => {
    container({ blocked: true });
    run("snapshot");
    assert.equal(readFileSync(target(), "utf8"), SOURCE);
  });

  it("saves no replaced copy for a blocked container", () => {
    container({ blocked: true });
    mkdirSync(path.dirname(applied()), { recursive: true });
    writeFileSync(applied(), '{"Enabled": true, "Threshold": 50.0}');
    run("snapshot");
    assert.equal(existsSync(replaced()) && readdirSync(replaced()).length, false);
  });
});

describe("apply", () => {
  it("writes a readable domain's values", () => {
    container({ blocked: false });
    run("snapshot");
    deploy();
    run("apply");
    assert.match(loggedCalls(), new RegExp(`write ${DOMAIN} Enabled -bool true`));
  });

  it("skips a blocked container: no writes, nothing recorded, says why", () => {
    container({ blocked: true });
    run("snapshot");
    deploy();
    const r = run("apply");
    assert.doesNotMatch(loggedCalls(), /write|delete/);
    assert.equal(existsSync(applied()), false);
    assert.match(r.stderr, new RegExp(`${DOMAIN}.*App Data`));
  });

  it("is quiet about a blocked container when the source matches the last apply", () => {
    container({ blocked: true });
    mkdirSync(path.dirname(applied()), { recursive: true });
    writeFileSync(applied(), '{"Enabled": true, "Threshold": 50.0}');
    run("snapshot");
    deploy();
    const r = run("apply");
    assert.equal(r.stderr, "");
  });
});

describe("quit_app", () => {
  // An app that rewrites its prefs from memory (Hazel) undoes a write made
  // while it runs, so apply quits it around the write and reopens it.
  const QUITTING = SOURCE.replace(`domain = "${DOMAIN}"`, `domain = "${DOMAIN}"\nquit_app = "Example"`);

  function stubApp({ running }) {
    const bin = env.PATH.split(":")[0];
    const quit = path.join(bin, "quit.flag");
    writeFileSync(path.join(bin, "osascript"), `#!/bin/sh
case "$*" in
  *"to quit"*) echo "osascript quit" >> "${calls}"; touch "${quit}" ;;
  *"is running"*) if [ -n "${running ? "y" : ""}" ] && [ ! -e "${quit}" ]; then echo true; else echo false; fi ;;
esac
`);
    writeFileSync(path.join(bin, "open"), `#!/bin/sh\necho "open $*" >> "${calls}"\n`);
    chmodSync(path.join(bin, "osascript"), 0o755);
    chmodSync(path.join(bin, "open"), 0o755);
  }

  function applyQuitting() {
    writeFileSync(path.join(src, "dot_local/state/dotfiles/defaults/app.toml"), QUITTING);
    container({ blocked: false });
    run("snapshot");
    writeFileSync(target(), QUITTING);
    return run("apply");
  }

  it("quits a running app, writes, then reopens it in the background", () => {
    stubApp({ running: true });
    applyQuitting();
    const log = loggedCalls().split("\n").filter((l) => /quit|write|open -/.test(l));
    assert.equal(log[0], "osascript quit");
    assert.match(log[1], new RegExp(`^write ${DOMAIN} `));
    assert.equal(log.at(-1), "open -gja Example");
  });

  it("only writes when the app isn't running", () => {
    stubApp({ running: false });
    applyQuitting();
    assert.doesNotMatch(loggedCalls(), /osascript quit|open -/);
    assert.match(loggedCalls(), new RegExp(`write ${DOMAIN} Enabled`));
  });
});

describe("dict values", () => {
  // MASShortcut-style keys (Itsycal's GlobalShortcut) hold a dict; `{}` is "no
  // shortcut". A non-empty dict must snapshot as drift, never crash the hook.
  const call = (expr) => {
    const code = `
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("ds", ${JSON.stringify(script)})
ds = importlib.util.module_from_spec(spec); spec.loader.exec_module(ds)
try:
    print(json.dumps(${expr}))
except ds.FormatError as e:
    print(json.dumps({"error": str(e)}))
`;
    const r = spawnSync("python3", ["-I", "-B", "-c", code], { encoding: "utf8" });
    assert.equal(r.stderr, "");
    return JSON.parse(r.stdout);
  };

  it("parses, formats and writes an empty dict", () => {
    assert.deepEqual(call('ds.parse_value("{}")'), {});
    assert.equal(call("ds.format_value({})"), "{}");
    assert.deepEqual(call("ds.write_args({})"), ["-dict"]);
    assert.equal(call('ds.same(ds.parse_value("{}"), {})'), true);
  });

  it("formats a non-empty dict for diffing but won't write it", () => {
    const text = call('ds.format_value({"keyCode": 40, "modifierFlags": 1048576})');
    assert.equal(text, '{ "keyCode" = 40, "modifierFlags" = 1048576 }');
    assert.deepEqual(call(`ds.parse_value(${JSON.stringify(text)})`), { keyCode: 40, modifierFlags: 1048576 });
    assert.equal(call('ds.same(ds.parse_value("{}"), {"keyCode": 40})'), false);
    assert.match(call('ds.write_args({"keyCode": 40})').error, /only an empty dict/);
  });

  // Amphetamine's "Trigger Data": an array of dicts that hold arrays.
  const TRIGGERS = '[{ "Name" = "On, AC [x] }", "Enabled" = true, "Delay" = 2, "Skip" = [], "TypeIDs" = ["8"] }]';

  it("round-trips an array of dicts", () => {
    assert.deepEqual(call(`ds.parse_value(${JSON.stringify(TRIGGERS)})`), [
      { Name: "On, AC [x] }", Enabled: true, Delay: 2, Skip: [], TypeIDs: ["8"] },
    ]);
    assert.equal(call(`ds.format_value(ds.parse_value(${JSON.stringify(TRIGGERS)}))`), TRIGGERS);
  });

  it("writes an array of dicts as a plist, keeping types", () => {
    const parsed = `ds.parse_value(${JSON.stringify(TRIGGERS)})`;
    assert.equal(call(`len(ds.write_args(${parsed}))`), 1);
    assert.equal(call(`ds.same(ds.plistlib.loads(ds.write_args(${parsed})[0].encode()), ${parsed})`), true);
  });

  it("tells a bool from an int inside a nested dict", () => {
    assert.equal(call('ds.same([{"a": True}], [{"a": 1}])'), false);
    assert.equal(call('ds.same([{"a": True}], [{"a": True}])'), true);
  });

  it("rejects malformed nesting", () => {
    for (const bad of ['[{ "a" = 1 ]', '[1 2]', '{ "a" 1 }', '[1] x', '[1', '{ "a" = 1', '["a]']) {
      assert.ok(call(`ds.parse_value(${JSON.stringify(bad)})`).error, bad);
    }
  });

  it("still reads the reserved data and unset forms", () => {
    assert.equal(call('ds.parse_value("{ unset = true }") is ds.UNSET'), true);
    assert.deepEqual(call('ds.format_value(ds.parse_value(\'{ data = "00ff" }\'))'), '{ data = "00ff" }');
  });
});
