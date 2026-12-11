/**
 * Tests for `keybinds` (home/dot_local/bin/executable_keybinds, code in
 * home/dot_local/share/keybinds/kb).
 *
 * Each test builds a fake HOME holding deployed configs and runs the CLI with
 * `python3 -I`. The acceptance tests use the repo's real Hammerspoon, Rex and
 * Contexts configs, rendered with a minimal template stand-in (the test job
 * has no chezmoi), so they fail when a config change adds or removes a
 * conflict: update the expectations here when that's intended.
 */

import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const cli = path.join(repo, "home/dot_local/bin/executable_keybinds");

const HS = ".config/hammerspoon/init.lua";
const REX = ".config/rex/init.lua";
const REX_SC = "Library/Application Support/com.superlogical.rex/Shortcuts/shortcuts.json";
const CONTEXTS = ".local/state/dotfiles/defaults/contexts.toml";
const AERO = ".config/aerospace/aerospace.toml";
const TUNA = ".config/tuna/config.toml";
const KARABINER = ".config/karabiner/karabiner.json";

// Just enough of chezmoi's templating for init.lua.tmpl: the non-work branch
// of `if has "work" .extras` and a default browser.
function renderHammerspoon(src) {
  return src
    .replace(/\{\{-?\s*if has "work" \.extras\s*-?\}\}[\s\S]*?\{\{-?\s*else\s*-?\}\}([\s\S]*?)\{\{-?\s*end\s*-?\}\}/g, "$1")
    .replaceAll("{{ .default_browser }}", "Safari");
}

function realFiles() {
  const read = (p) => readFileSync(path.join(repo, p), "utf8");
  return {
    [HS]: renderHammerspoon(read("home/dot_config/hammerspoon/init.lua.tmpl")),
    [REX]: read("home/dot_config/rex/init.lua"),
    [REX_SC]: read("home/private_Library/private_Application Support/com.superlogical.rex/Shortcuts/shortcuts.json"),
    [CONTEXTS]: read("home/dot_local/state/dotfiles/defaults/contexts.toml"),
    [AERO]: read("home/dot_config/aerospace/aerospace.toml"),
  };
}

function makeHome(files) {
  const home = mkdtempSync(path.join(tmpdir(), "keybinds-"));
  for (const [rel, content] of Object.entries(files)) {
    mkdirSync(path.dirname(path.join(home, rel)), { recursive: true });
    writeFileSync(path.join(home, rel), content);
  }
  return home;
}

// Repo-only sources (Karabiner EDN, the macOS hotkeys script) stay off unless
// a test passes --repo: chezmoi would otherwise find the developer's checkout.
function run(home, args, env = {}) {
  const repoArgs = args.includes("--repo") ? [] : ["--repo", "none"];
  const res = spawnSync("python3", ["-I", cli, ...args, ...repoArgs, "--home", home], {
    encoding: "utf8",
    env: { ...process.env, ...env },
  });
  assert.equal(res.stderr, "", `stderr: ${res.stderr}`);
  return res;
}

function collect(home, env, extra = []) {
  const lines = run(home, ["collect", ...extra], env).stdout.trim().split("\n").filter(Boolean).map((l) => JSON.parse(l));
  return {
    rows: lines.filter((l) => l.chord),
    coverage: Object.fromEntries(lines.filter((l) => l.coverage).map((l) => [l.coverage, l])),
  };
}

function conflicts(home, env, extra = []) {
  const res = run(home, ["check", "--json", ...extra], env);
  const list = res.stdout.trim().split("\n").filter(Boolean).map((l) => JSON.parse(l));
  return { status: res.status, list };
}

describe("real configs", () => {
  const home = makeHome(realFiles());

  it("flags exactly the Contexts vs Hammerspoon cmd+` collision", () => {
    const { status, list } = conflicts(home);
    const confirmed = list.filter((c) => c.status === "confirmed");
    assert.deepEqual(
      confirmed.map((c) => [c.chord, [c.a.app, c.b.app].sort()]),
      [["cmd+`", ["Contexts", "Hammerspoon"]]],
    );
    assert.equal(status, 1);
  });

  it("reads the guarded bindings with their contexts", () => {
    const { rows } = collect(home);
    const find = (app, chord) => rows.filter((r) => r.app === app && r.chord === chord);

    const [leader] = find("Hammerspoon", "ctrl+space");
    assert.equal(leader.kind, "prefix");
    assert.equal(leader.enabled, true);
    assert.deepEqual(leader.when, { app_in: ["com.chabomakers.Antinote"] });
    assert.deepEqual(find("Hammerspoon", "ctrl+space q")[0].when, { app_in: ["com.chabomakers.Antinote"] });

    assert.deepEqual(find("Hammerspoon", "shift+cmd+n")[0].when, { app_in: ["com.mitchellh.ghostty"] });

    for (const k of ["h", "j", "k", "l"]) {
      assert.deepEqual(find("Rex", `ctrl+${k}`)[0].when, {
        app_in: ["com.superlogical.rex"],
        fg_proc_not_in: ["nvim", "vim"],
      });
    }

    const altTab = find("Contexts", "alt+tab");
    assert.ok(altTab.length > 0);
    assert.ok(altTab.every((r) => r.enabled === false));
  });

  it("models F19 as a held mode with forwarded keys", () => {
    const { rows } = collect(home);
    const f19 = rows.find((r) => r.chord === "f19");
    assert.equal(f19.kind, "prefix");
    assert.match(f19.action, /tap: escape/);
    const a = rows.find((r) => r.chord === "f19+a");
    assert.equal(a.kind, "remap");
    assert.equal(a.to_chord, "ctrl+alt+shift+cmd+a");
    assert.equal(rows.find((r) => r.chord === "f19+t").action, "launch Rex");
  });

  it("reports Rex's external configs as partial coverage", () => {
    const { coverage } = collect(home);
    assert.equal(coverage.Rex.status, "partial");
    assert.match(coverage.Rex.detail, /raptor/);
    assert.equal(coverage.Contexts.status, "scanned");
  });

  it("decodes Rex sequences and settings removals", () => {
    const { rows } = collect(home);
    assert.equal(rows.find((r) => r.app === "Rex" && r.chord === "ctrl+space x").action, "pane.close");
    const removed = rows.filter((r) => r.kind === "unbind").map((r) => r.chord).sort();
    assert.deepEqual(removed, ["cmd+n", "shift+cmd+n"]);
    assert.equal(rows.find((r) => r.app === "Rex" && r.chord === "left").when.mode, "resize");
  });
});

describe("real configs with repo sources", () => {
  const home = makeHome(realFiles());
  const withRepo = ["--repo", repo];

  it("adds no conflicts", () => {
    const { list } = conflicts(home, {}, withRepo);
    assert.deepEqual(list.filter((c) => c.status === "confirmed").map((c) => c.chord), ["cmd+`"]);
  });

  it("reads Karabiner from the EDN when nothing is compiled", () => {
    const { rows, coverage } = collect(home, {}, withRepo);
    assert.equal(coverage.Karabiner.detail, "data/karabiner/karabiner.edn");
    const caps = rows.find((r) => r.app === "Karabiner" && r.chord === "capslock");
    assert.equal(caps.to_chord, "f19");
    const jk = rows.find((r) => r.chord === "j&k");
    assert.ok(jk.when.app_not_in.includes("com.superlogical.rex"));
  });

  it("reads the macOS hotkeys script", () => {
    const { rows, coverage } = collect(home, {}, withRepo);
    assert.equal(coverage.macOS.status, "scanned");
    const mac = rows.filter((r) => r.app === "macOS");
    assert.ok(mac.length > 0);
    assert.ok(mac.every((r) => r.layer === "os"));
  });

  it("reads AeroSpace modes as sequences", () => {
    const { rows } = collect(home);
    const aero = rows.filter((r) => r.app === "AeroSpace");
    const prefixes = aero.filter((r) => r.kind === "prefix").map((r) => r.chord);
    assert.ok(prefixes.length > 0);
    assert.ok(aero.some((r) => prefixes.some((p) => r.chord.startsWith(`${p} `))));
  });
});

describe("sources", () => {
  it("walks the Tuna combo tree and decodes carbon hotkeys", () => {
    const toml = `
[hotkeys.app.comboMode]
carbonKeyCode = 49
carbonModifiers = 2304

[[hotkeys.custom]]
shortcut = { carbonKeyCode = 40, carbonModifiers = 4352 }
command = { actionIdentifier = "tuna.actions/open", subjectIdentifiers = ["tuna.applications/Rex.app"] }

[[comboMode.bindings]]
key = "t"
destination = { type = "group", bindings = [{ key = "n", label = "new note", destination = {} }] }
`;
    const { rows } = collect(makeHome({ [TUNA]: toml }));
    const tuna = Object.fromEntries(rows.filter((r) => r.app === "Tuna").map((r) => [r.chord, r]));
    assert.equal(tuna["alt+cmd+space"].kind, "prefix");
    assert.equal(tuna["alt+cmd+space t n"].action, "new note");
    assert.equal(tuna["ctrl+cmd+k"].action, "open Rex");
  });

  it("prefers the compiled karabiner.json and flags remapped-away keys", () => {
    const json = JSON.stringify({
      profiles: [{
        selected: true,
        simple_modifications: [{ from: { key_code: "caps_lock" }, to: [{ key_code: "f19" }] }],
        // goku writes dashed keys and `key`, as karabiner.json on this Mac has them.
        complex_modifications: { rules: [{ manipulators: [{
          type: "basic",
          from: { simultaneous: [{ key: "j" }, { key: "k" }] },
          to: [{ key: "right_control" }],
        }] }] },
      }],
    });
    const home = makeHome({
      [KARABINER]: json,
      [HS]: `hs.hotkey.bind({}, "capslock", function() hs.alert.show("caps") end)`,
    });
    const { coverage } = collect(home);
    assert.equal(coverage.Karabiner.detail, `~/${KARABINER}`);
    assert.ok(collect(home).rows.some((r) => r.chord === "j&k" && r.action === "send right_control"));
    const { status, list } = conflicts(home);
    assert.equal(status, 1);
    assert.deepEqual(list.map((c) => [c.chord, c.b.app, c.reason]), [["capslock", "Hammerspoon", "unreachable: capslock → f19"]]);
  });
});

describe("export", () => {
  it("merges profiles, tags profile-only rows and detects a stale file", () => {
    const base = makeHome({ [TUNA]: `[hotkeys.app.activate]\ncarbonKeyCode = 49\ncarbonModifiers = 2304\n` });
    const moov = makeHome({
      [TUNA]: `[hotkeys.app.activate]\ncarbonKeyCode = 49\ncarbonModifiers = 2304\n[[hotkeys.custom]]\nshortcut = { carbonKeyCode = 40, carbonModifiers = 4352 }\ncommand = { actionIdentifier = "a/open", subjectIdentifiers = ["x"] }\n`,
    });
    const out = path.join(mkdtempSync(path.join(tmpdir(), "keybinds-export-")), "keybinds.md");
    const args = ["export", "--repo", "none", "--context", `base=${base}`, "--context", `moov=${moov}`, "--out", out];
    const res = spawnSync("python3", ["-I", cli, ...args], { encoding: "utf8" });
    assert.equal(res.stderr, "");
    const md = readFileSync(out, "utf8");
    assert.match(md, /\| `alt\+cmd\+space` \| open Tuna \| +\|/);
    assert.match(md, /\| `ctrl\+cmd\+k` \| open x \| \*moov only\* \|/);

    const fresh = spawnSync("python3", ["-I", cli, ...args, "--check"], { encoding: "utf8" });
    assert.equal(fresh.status, 0);
    writeFileSync(out, md + "edited\n");
    const stale = spawnSync("python3", ["-I", cli, ...args, "--check"], { encoding: "utf8" });
    assert.equal(stale.status, 1);
    assert.match(stale.stdout + stale.stderr, /mise run keybinds/);
  });
});

describe("check", () => {
  it("treats an intended overlap as no failure", () => {
    const home = makeHome({
      ...realFiles(),
      ".config/keybinds/sources.toml": `[[intended]]\nchord = "cmd+\`"\napps = ["Hammerspoon", "Contexts"]\nreason = "testing"\n`,
    });
    const { status, list } = conflicts(home);
    assert.equal(status, 0);
    assert.deepEqual(list.map((c) => [c.chord, c.status, c.reason]), [["cmd+`", "intended", "testing"]]);
  });

  it("skips Lua sources without failing when no interpreter is found", () => {
    const home = makeHome(realFiles());
    const env = { KEYBINDS_LUA: "/nonexistent/lua" };
    const { coverage } = collect(home, env);
    assert.equal(coverage.Hammerspoon.status, "unavailable");
    assert.equal(coverage.Rex.status, "unavailable");
    assert.equal(conflicts(home, env).status, 0);
  });

  it("exits 0 with nothing deployed", () => {
    const res = run(makeHome({}), ["check"]);
    assert.equal(res.status, 0);
    assert.match(res.stdout, /Hammerspoon: .*not found/);
  });
});

describe("hammerspoon harness", () => {
  it("runs the config sandboxed: no file writes, no commands", () => {
    const out = mkdtempSync(path.join(tmpdir(), "keybinds-out-"));
    const marker = path.join(out, "written");
    const home = makeHome({
      [HS]: [
        `local f = io.open("${marker}", "w")`,
        `if f then f:write("x") f:close() end`,
        `os.execute("touch ${marker}")`,
        `hs.hotkey.bind({"cmd", "alt"}, "J", function() os.execute("touch ${marker}") end)`,
      ].join("\n"),
    });
    const { rows } = collect(home);
    assert.equal(existsSync(marker), false);
    const [row] = rows.filter((r) => r.app === "Hammerspoon");
    assert.equal(row.chord, "alt+cmd+j");
    assert.equal(row.action, `run touch ${marker}`);
  });

  it("reports an unannotated event tap as partial", () => {
    const home = makeHome({ [HS]: "t = hs.eventtap.new({}, function() end)\nt:start()\n" });
    const { coverage } = collect(home);
    assert.equal(coverage.Hammerspoon.status, "partial");
    assert.match(coverage.Hammerspoon.detail, /unread event tap at line 1/);
  });

  it("reports a bad annotation instead of crashing", () => {
    const home = makeHome({ [HS]: "-- keybind: bogus=1\nhs.hotkey.bind('cmd', 'k', function() end)\n" });
    const { coverage } = collect(home);
    assert.equal(coverage.Hammerspoon.status, "unavailable");
    assert.match(coverage.Hammerspoon.detail, /unknown annotation key 'bogus'/);
  });
});

describe("engine", () => {
  // Rex ctrl+j skips nvim (passes the key through) but still eats it in lazygit.
  const script = `
import sys
sys.path.insert(0, ${JSON.stringify(path.join(repo, "home/dot_local/share/keybinds"))})
from kb.engine import find
from kb.model import Row, When
rex = Row("terminal", "Rex", "ctrl+j", "focus pane",
          when=When(app_in=["rex"], fg_proc_not_in=["nvim", "vim"]))
nvim = Row("tui", "nvim", "ctrl+j", "window down", when=When(app_in=["rex"], fg_proc_in=["nvim"]))
lazygit = Row("tui", "lazygit", "ctrl+j", "next commit", when=When(app_in=["rex"], fg_proc_in=["lazygit"]))
vscode = Row("app", "VS Code", "ctrl+j", "panel", when=When(expr="editorFocus"))
other = Row("global", "X", "ctrl+j", "other", when=When(app_in=["other"]))
for c in find([rex, nvim, lazygit, vscode, other]):
    print(c.status, c.a.app, c.b.app)
`;

  it("respects foreground-process and app contexts", () => {
    const res = spawnSync("python3", ["-I", "-B", "-c", script], { encoding: "utf8" });
    assert.equal(res.stderr, "");
    assert.deepEqual(res.stdout.trim().split("\n").sort(), [
      "confirmed Rex lazygit",
      "possible Rex VS Code",
      "possible VS Code X",
      "possible lazygit VS Code",
      "possible nvim VS Code",
    ]);
  });
});
