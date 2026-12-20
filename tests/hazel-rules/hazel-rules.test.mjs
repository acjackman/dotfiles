/**
 * Tests for home/dot_local/bin/executable_hazel-rules.
 *
 * Runs the script against a fake HOME, with a stub `osascript` on PATH that
 * answers "0" (every new rule found and switched on), so nothing talks to the
 * real Hazel. fixtures/label-rule.hazelrules is an export from Hazel 6.1.2.
 */

import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const script = path.resolve(here, "../../home/dot_local/bin/executable_hazel-rules");
const fixture = path.join(here, "fixtures/label-rule.hazelrules");

const DOWNLOADS = `folder = "~/Downloads"

[[rule]]
id = "17E0F52D-F7E9-4D9C-A515-E516FB99A5DC"
name = "Old downloads to Dump"
conditions = [{ attr = "dateAdded", op = "not_in_last", amount = 1, unit = "day" }]
actions = [{ move = "~/dump" }]
`;

// The real interpreter: the mise shim on PATH won't run under a fake HOME.
const python = spawnSync("python3", ["-c", "import sys; print(sys.executable)"], {
  encoding: "utf8",
}).stdout.trim();

let home, rulesDir, env;

function run(args, { host = "Here", extras = "personal", status = 0 } = {}) {
  const r = spawnSync(
    python,
    ["-I", script, "--rules-dir", rulesDir, "--host", host, "--extras", extras, ...args],
    { env, encoding: "utf8" },
  );
  assert.equal(r.status, status, r.stderr + r.stdout);
  return r;
}

const show = (file) => run(["show", file]).stdout;
const syncFile = () => path.join(home, ".config/hazel/Downloads.hazelrules");
const replaced = () => path.join(home, ".local/state/dotfiles/replaced/hazel");
const writeRules = (name, text) => writeFileSync(path.join(rulesDir, name), text);

// Write the sync file from other TOML, standing in for an edit in Hazel's UI.
function hazelEdits(toml) {
  const dir = mkdtempSync(path.join(tmpdir(), "hazel-ui-"));
  writeFileSync(path.join(dir, "downloads.toml"), toml);
  const r = spawnSync(python, ["-I", script, "--rules-dir", dir, "--host", "Here",
    "--extras", "", "apply"], { env: { ...env, XDG_STATE_HOME: dir }, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
}

beforeEach(() => {
  home = mkdtempSync(path.join(tmpdir(), "hazel-rules-"));
  rulesDir = path.join(home, "rules");
  mkdirSync(rulesDir);
  const bin = path.join(home, "bin");
  mkdirSync(bin);
  writeFileSync(path.join(bin, "osascript"), "#!/bin/sh\necho 0\n");
  chmodSync(path.join(bin, "osascript"), 0o755);
  env = { PATH: `${bin}:/usr/bin:/bin`, HOME: home };
});

describe("show", () => {
  it("turns a Hazel export into readable TOML", () => {
    const out = show(fixture);
    assert.match(out, /name = "No Longer New Items"/);
    assert.match(out, /\{ attr = "dateAdded", op = "not_in_last", amount = 1, unit = "day" \}/);
    assert.match(out, /\{ label = 0 \}/);
    assert.doesNotMatch(out, /raw =/);
  });
});

describe("apply", () => {
  it("writes a sync file Hazel can check: magic, version, sha256 of the body", () => {
    writeRules("downloads.toml", DOWNLOADS);
    run(["apply"]);
    const data = readFileSync(syncFile());
    assert.equal(data.subarray(0, 4).toString(), "HZLR");
    assert.equal(data.readUInt32BE(4), 27);
    const digest = createHash("sha256").update(data.subarray(40)).digest();
    assert.deepEqual(data.subarray(8, 40), digest);
    const out = show(syncFile());
    assert.match(out, /name = "Old downloads to Dump"/);
    assert.match(out, /\{ move = "~\/dump" \}/);
  });

  it("is idempotent", () => {
    writeRules("downloads.toml", DOWNLOADS);
    run(["apply"]);
    const first = readFileSync(syncFile());
    assert.equal(run(["apply"]).stdout, "");
    assert.deepEqual(readFileSync(syncFile()), first);
  });

  it("skips folders and rules meant for other machines", () => {
    writeRules("downloads.toml", `${DOWNLOADS}
[[rule]]
name = "Only on Other"
hosts = ["Other"]
conditions = [{ attr = "dateAdded", op = "not_in_last", amount = 2, unit = "week" }]
actions = [{ label = 0 }]

[[rule]]
name = "Only on work machines"
extras = ["moov"]
actions = [{ label = 0 }]
`);
    writeRules("desktop.toml", `folder = "~/Desktop"\nhosts = ["Other"]\n`);
    run(["apply"]);
    const out = show(syncFile());
    assert.match(out, /Old downloads to Dump/);
    assert.doesNotMatch(out, /Only on/);
    assert.equal(existsSync(path.join(home, ".config/hazel/Desktop.hazelrules")), false);
  });

  it("saves the sync file before replacing edits made in Hazel", () => {
    writeRules("downloads.toml", DOWNLOADS);
    run(["apply"]);
    assert.equal(existsSync(replaced()), false);
    hazelEdits(DOWNLOADS.replace("Old downloads to Dump", "Renamed in Hazel"));
    run(["apply"]);
    const saved = readdirSync(replaced());
    assert.equal(saved.length, 1);
    assert.match(show(path.join(replaced(), saved[0])), /Renamed in Hazel/);
    assert.match(show(syncFile()), /Old downloads to Dump/);
  });

  it("asks Hazel to switch on the rules it adds, and fails when Hazel isn't open", () => {
    writeFileSync(path.join(home, "bin/osascript"), "#!/bin/sh\necho 'not running'\n");
    writeRules("downloads.toml", DOWNLOADS);
    const r = run(["apply"], { status: 1 });
    assert.match(r.stdout, /adds synced rules disabled/);
  });
});

describe("decode", () => {
  it("takes Hazel's rules back, keeping filters and other machines' rules", () => {
    writeRules("downloads.toml", `folder = "~/Downloads"

[[rule]]
id = "AAAAAAAA-0000-0000-0000-000000000001"
name = "Other machine"
hosts = ["Other"]
actions = [{ label = 0 }]

[[rule]]
id = "AAAAAAAA-0000-0000-0000-000000000002"
name = "Shared"
extras = ["personal"]
actions = [{ label = 0 }]
`);
    hazelEdits(`folder = "~/Downloads"

[[rule]]
id = "AAAAAAAA-0000-0000-0000-000000000002"
name = "Shared, renamed in Hazel"
actions = [{ label = 0 }]

[[rule]]
id = "AAAAAAAA-0000-0000-0000-000000000003"
name = "Made in Hazel"
actions = [{ move = "~/dump" }]
`);
    const r = run(["decode"]);
    assert.match(r.stdout, /`Made in Hazel` is new; added with hosts = \['Here'\]/);
    const toml = readFileSync(path.join(rulesDir, "downloads.toml"), "utf8");
    const names = [...toml.matchAll(/^name = "(.*)"$/gm)].map((m) => m[1]);
    assert.deepEqual(names, ["Other machine", "Shared, renamed in Hazel", "Made in Hazel"]);
    assert.match(toml, /name = "Shared, renamed in Hazel"\nextras = \["personal"\]/);
    assert.match(toml, /name = "Made in Hazel"\nhosts = \["Here"\]/);
  });

  it("flags a rule that is in the TOML but gone from Hazel, and keeps it", () => {
    writeRules("downloads.toml", DOWNLOADS);
    run(["apply"]);
    hazelEdits(`folder = "~/Downloads"\n`);
    const r = run(["decode"]);
    assert.match(r.stdout, /`Old downloads to Dump` is in the TOML for Here but not in Hazel/);
    assert.match(readFileSync(path.join(rulesDir, "downloads.toml"), "utf8"), /Old downloads/);
  });
});

describe("archive round trip", () => {
  // The archive must keep each value inline or as its own object, as Hazel
  // wrote it: Hazel rejected a file that moved NSString's NS.string out.
  it("keeps inline strings inline", () => {
    const code = `
import importlib.machinery, importlib.util, plistlib, sys
from plistlib import UID
loader = importlib.machinery.SourceFileLoader("h", sys.argv[1])
h = importlib.util.module_from_spec(importlib.util.spec_from_loader("h", loader))
loader.exec_module(h)
raw = plistlib.dumps({"$version": 100000, "$archiver": "NSKeyedArchiver",
  "$top": {"root": UID(1)}, "$objects": ["$null",
  {"NS.string": "1-2", "$class": UID(2)},
  {"$classname": "NSMutableString", "$classes": ["NSMutableString", "NSString", "NSObject"]}]},
  fmt=plistlib.FMT_BINARY)
again = plistlib.loads(h.archive(h.unarchive(raw)))
print(type(again["$objects"][again["$top"]["root"].data]["NS.string"]).__name__)
`;
    const r = spawnSync(python, ["-I", "-c", code, script], { env, encoding: "utf8" });
    assert.equal(r.stdout.trim(), "str", r.stderr);
  });

  // Hazel 6.1 archives a move with three options, unticked ones as 0, and
  // a bookmark holding the home path, which must stay out of the TOML.
  it("reads Hazel 6.1's move options and keeps bookmarks out of raw parts", () => {
    const code = `
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("h", sys.argv[1])
h = importlib.util.module_from_spec(importlib.util.spec_from_loader("h", loader))
loader.exec_module(h)
Obj, Ref = h.Obj, h.Ref
folder = Obj("HazelConcreteFolder", {"path": "~/dump", "needsPolling": False, "isPaused": False,
  "identifier": Obj("NSMutableString", {"NS.string": h.InlineStr("1-2")}),
  "alias": Obj("NoodleFileAlias", {"path": "~/dump", "type": Ref(1), "bookmark": Ref(b"book/Users/me")})})
move = Obj("HazelMoveAction", {"parameter": folder, "options": h.ns_dict({
  "throwAwayDupes": Ref(True), "replaceExisting": Ref(0), "keepFolderStructure": Ref(0)})})
print(h.parse_action(move))
h.CLASSES["HazelOtherAction"] = ["HazelOtherAction", "HazelAction", "NSObject"]
odd = Obj("HazelOtherAction", {"parameter": folder})
print(b"/Users/me" in __import__("base64").b64decode(h.parse_action(odd)["raw"]))
`;
    const r = spawnSync(python, ["-I", "-c", code, script], { env, encoding: "utf8" });
    assert.equal(r.stdout, "{'move': '~/dump', 'throw_away_dupes': True}\nFalse\n", r.stderr);
  });

  it("keeps parts it can't read as raw, losslessly", () => {
    // An action class this script doesn't know; same length, so the binary
    // plist's offsets still hold.
    const odd = path.join(home, "odd.hazelrules");
    const data = readFileSync(fixture);
    writeFileSync(odd, Buffer.from(data.toString("latin1").replaceAll(
      "HazelLabelAction", "HazelOtherAction"), "latin1"));
    const out = show(odd);
    assert.match(out, /\{ class = "HazelOtherAction", raw = "[A-Za-z0-9+/=]+" \}/);
    writeRules("downloads.toml", out.replace('folder = "?"', 'folder = "~/Downloads"'));
    run(["apply"]);
    assert.equal(show(syncFile()), out);
  });
});
