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
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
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
const INTENDED = ".config/keybinds/sources.toml";
const VSCODE = "Library/Application Support/Code/User/keybindings.json";
const T3 = ".t3/userdata/keybindings.json";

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
    [INTENDED]: read("home/dot_config/keybinds/sources.toml"),
    [VSCODE]: read("home/private_Library/private_Application Support/Code/User/keybindings.json"),
    ".config/tmux/tmux.conf": read("home/dot_config/tmux/tmux.conf"),
    ".config/tmux/tmux.reset.conf": read("home/dot_config/tmux/tmux.reset.conf"),
    ".config/lazygit/config.yml": read("home/dot_config/lazygit/config.yml"),
    ".config/yazi/keymap.toml": read("home/dot_config/yazi/keymap.toml"),
    ...nvimFiles(),
  };
}

// The nvim tree is plain Lua; only chezmoi's exact_ prefix needs dropping.
function nvimFiles() {
  const out = {};
  const walk = (src, dest) => {
    for (const e of readdirSync(path.join(repo, src), { withFileTypes: true })) {
      if (e.isDirectory()) walk(`${src}/${e.name}`, `${dest}/${e.name.replace(/^exact_/, "")}`);
      else if (e.name.endsWith(".lua")) out[`${dest}/${e.name}`] = readFileSync(path.join(repo, src, e.name), "utf8");
    }
  };
  walk("home/dot_config/nvim", ".config/nvim");
  return out;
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

  it("flags exactly the known collisions", () => {
    const { status, list } = conflicts(home);
    const confirmed = list.filter((c) => c.status === "confirmed");
    assert.deepEqual(
      confirmed.map((c) => [c.chord, [c.a.app, c.b.app].sort()]),
      [
        ["-", ["nvim", "nvim"]],
        ["cmd+`", ["Contexts", "Hammerspoon"]],
        ["ctrl+j", ["Rex", "lazygit"]],
        ["ctrl+k", ["Rex", "lazygit"]],
      ],
    );
    assert.equal(status, 1);
  });

  it("accepts the repo's intended overlaps", () => {
    const intended = conflicts(home).list.filter((c) => c.status === "intended");
    assert.ok(intended.some((c) => c.chord === "ctrl+space x" && c.reason.includes("migrated")));
    assert.ok(intended.some((c) => c.chord === "g o"));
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
    const removed = rows.filter((r) => r.app === "Rex" && r.kind === "unbind").map((r) => r.chord).sort();
    assert.deepEqual(removed, ["cmd+n", "shift+cmd+n"]);
    assert.equal(rows.find((r) => r.app === "Rex" && r.chord === "left").when.mode, "resize");
  });
});

describe("real configs with repo sources", () => {
  const home = makeHome(realFiles());
  const withRepo = ["--repo", repo];

  it("adds no conflicts", () => {
    const confirmed = (extra) => conflicts(home, {}, extra).list.filter((c) => c.status === "confirmed").map((c) => c.chord);
    assert.deepEqual(confirmed(withRepo), confirmed([]));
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

describe("phase 2 sources", () => {
  const rowsOf = (files, app) => collect(makeHome(files)).rows.filter((r) => r.app === app);
  // First row per chord and mode.
  const byChord = (rows) => Object.fromEntries(rows.reverse().map((r) => [`${r.chord}|${r.when?.mode ?? ""}`, r]));

  it("reads tmux tables, the prefix and source-file", () => {
    const rows = byChord(rowsOf({
      ".config/tmux/tmux.conf": "source-file ~/.config/tmux/extra.conf\nbind -n M-h select-pane -L\nbind -T copy-mode-vi v send -X begin-selection\n",
      ".config/tmux/extra.conf": "set -g prefix C-Space\nbind x kill-pane\nbind C-R run-shell 'echo'\nbind -N 'split it' '|' split-window -h\nunbind '\"'\n",
    }, "tmux"));
    assert.equal(rows["ctrl+space|"].kind, "prefix");
    assert.equal(rows["ctrl+space x|"].action, "kill-pane");
    assert.ok(rows["ctrl+space ctrl+shift+r|"]);
    assert.equal(rows["ctrl+space ||"].action, "split it");
    assert.equal(rows['ctrl+space "|'].kind, "unbind");
    assert.equal(rows["alt+h|"].action, "select-pane -L");
    assert.deepEqual(rows["v|copy-mode-vi"].when, { fg_proc_in: ["tmux"], mode: "copy-mode-vi" });
  });

  it("reads Ghostty keybinds, global and ignored ones", () => {
    const rows = byChord(rowsOf({
      ".config/ghostty/config": "keybind = super+n=ignore\nkeybind = global:super+alt+ctrl+shift+grave_accent=toggle_quick_terminal\nkeybind = ctrl+a>n=new_window\n",
    }, "Ghostty"));
    assert.equal(rows["cmd+n|"].kind, "unbind");
    assert.equal(rows["ctrl+alt+shift+cmd+`|"].layer, "global");
    assert.equal(rows["ctrl+a n|"].action, "new_window");
  });

  it("reads zsh bindkey notation and keymaps", () => {
    const rows = byChord(rowsOf({
      ".config/zsh/zshrc.zsh": "bindkey '^X^E' edit-command-line\nbindkey -M viins 'jk' vi-cmd-mode\nzvm_bindkey viins '^R' atuin-search\nbindkey '^[[A' up-line\nbindkey -s '^xg' 'git status\\n'\n",
    }, "zsh"));
    assert.equal(rows["ctrl+x ctrl+e|"].action, "edit-command-line");
    assert.equal(rows["j k|viins"].action, "vi-cmd-mode");
    assert.equal(rows["ctrl+r|viins"].action, "atuin-search");
    assert.match(rows["ctrl+x g|"].action, /^type /);
    assert.equal(Object.keys(rows).length, 4);
  });

  it("reads nvim keymaps, plugin keys and which-key groups", () => {
    const rows = byChord(rowsOf({
      ".config/nvim/lua/config/options.lua": 'vim.g.mapleader = ","',
      ".config/nvim/lua/config/keymaps.lua": [
        'vim.keymap.set("n", "<leader>bs", "<cmd>update<cr>", { desc = "Save buffer" })',
        'vim.keymap.set({ "n", "x" }, "<C-p>", function() end)',
        'vim.keymap.set("n", "<leader>l", "<Nop>")',
        '-- vim.keymap.set("n", "<leader>z", "x")',
      ].join("\n"),
      ".config/nvim/lua/plugins/a.lua": 'return { { "x/y", keys = { { "<leader>a", "", desc = "+ai" }, { "<leader>n", false }, { "gx", function() end, desc = "Open", mode = { "n", "v" } } } } }',
      ".config/nvim/lua/plugins/which-key.lua": 'return { "folke/which-key.nvim", opts = { spec = { { "<leader>r", group = "run" } } } }',
      ".config/nvim/lua/plugins/vscode.lua": 'if not vim.g.vscode then\n  return {}\nend\nvim.keymap.set("n", "<leader>bs", "x", { desc = "vscode save" })',
      ".config/nvim/lua/plugins/example.lua": 'if true then return {} end\nvim.keymap.set("n", "Q", "x")',
    }, "nvim"));
    assert.equal(rows[", b s|n"].action, "Save buffer");
    assert.ok(rows["ctrl+p|x"]);
    assert.equal(rows[", l|n"].kind, "unbind");
    assert.equal(rows[", z|n"], undefined);
    assert.equal(rows[", a|n"].kind, "prefix");
    assert.equal(rows[", n|n"].kind, "unbind");
    assert.equal(rows["g x|v"].action, "Open");
    assert.equal(rows[", r|n"].action, "group: run");
    assert.equal(rows["shift+q|n"], undefined);
    const conflictsHere = conflicts(makeHome({
      ".config/nvim/lua/a.lua": 'vim.keymap.set("n", "<leader>bs", "a")\nif not vim.g.vscode then\nend',
      ".config/nvim/lua/plugins/vscode.lua": 'if not vim.g.vscode then return {} end\nvim.keymap.set("n", "<leader>bs", "b")',
    })).list;
    assert.deepEqual(conflictsHere, []);
  });

  it("reads lazygit, yazi and gh-dash overrides", () => {
    const lazygit = byChord(rowsOf({
      ".config/lazygit/config.yml": "gui:\n  theme: x # comment\nkeybinding:\n  universal:\n    quit: 'q'\n    scrollUpMain-alt1: <c-k>\n  commits:\n    moveDownCommit: J\ncustomCommands:\n  - key: '<c-r>'\n    context: 'files, commits'\n    command: git reset\n    description: reset\n",
    }, "lazygit"));
    assert.equal(lazygit["ctrl+k|"].action, "scrollUpMain-alt1");
    assert.equal(lazygit["shift+j|commits"].action, "moveDownCommit");
    assert.equal(lazygit["ctrl+r|files"].action, "reset");
    assert.equal(lazygit["ctrl+r|commits"].action, "reset");

    const yazi = byChord(rowsOf({
      ".config/yazi/keymap.toml": '[[mgr.prepend_keymap]]\non = ["g", "d"]\nrun = "cd ~/Downloads"\n[[input.keymap]]\non = "<Esc>"\nrun = "close"\ndesc = "Close"\n',
    }, "yazi"));
    assert.equal(yazi["g d|"].action, "cd ~/Downloads");
    assert.equal(yazi["escape|input"].action, "Close");

    const dash = byChord(rowsOf({
      ".config/gh-dash/config.yml": "keybindings:\n  universal:\n    - key: g\n      name: lazygit\n      command: lazygit\n  prs:\n    - key: ' '\n      builtin: checkout\n",
    }, "gh-dash"));
    assert.equal(dash["g|"].action, "lazygit");
    assert.equal(dash["space|prs"].action, "checkout");
  });

  it("reads VS Code-style keybindings, removals and T3's isMac", () => {
    const home = makeHome({
      [VSCODE]: '// comment\n[\n  { "key": "cmd+k cmd+s", "command": "x" },\n  { "key": "cmd+b", "command": "-toggle" },\n  { "key": "cmd+j", "command": "a", "when": "editorFocus" },\n  { "key": "cmd+j", "command": "b", "when": "terminalFocus" },\n]\n',
      [T3]: '[{ "key": "mod+b", "command": "sidebar.toggle" }, { "key": "ctrl+alt+[", "command": "t.prev", "when": "terminalFocus && !isMac" }, { "key": "cmd+shift+[", "command": "t.prev", "when": "terminalFocus && isMac" }]',
    });
    const { rows, coverage } = collect(home);
    const vs = byChord(rows.filter((r) => r.app === "VS Code"));
    assert.equal(vs["cmd+k cmd+s|"].action, "x");
    assert.equal(vs["cmd+b|"].kind, "unbind");
    const t3 = byChord(rows.filter((r) => r.app === "T3 Code"));
    assert.equal(t3["cmd+b|"].managed, false);
    assert.equal(t3["ctrl+alt+[|"].enabled, false);
    assert.equal(t3["shift+cmd+[|"].when.expr, "terminalFocus");
    assert.match(coverage["T3 Code"].detail, /not managed/);
    // Same-app when-clauses are VS Code's to resolve, not a conflict.
    assert.deepEqual(conflicts(home).list, []);
  });

  it("scopes foreground-process rows to terminals", () => {
    const home = makeHome({
      [HS]: '-- keybind: app_in=com.chabomakers.Antinote\nlocal m = hs.hotkey.modal.new({"ctrl"}, "space")\nm:bind({}, "q", function() m:exit() end)',
      ".config/tmux/tmux.conf": "set -g prefix C-Space\nbind q detach\n",
    });
    assert.deepEqual(conflicts(home).list, []);
  });
});

// Minimal XML plist writer for fixtures: strings, ints, bools, Buffers, dicts.
function plist(value) {
  const enc = (v) => {
    if (Buffer.isBuffer(v)) return `<data>${v.toString("base64")}</data>`;
    if (typeof v === "string") return `<string>${v.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</string>`;
    if (typeof v === "boolean") return v ? "<true/>" : "<false/>";
    if (typeof v === "number") return `<integer>${v}</integer>`;
    if (Array.isArray(v)) return `<array>${v.map(enc).join("")}</array>`;
    return `<dict>${Object.entries(v).map(([k, x]) => `<key>${k}</key>${enc(x)}`).join("")}</dict>`;
  };
  return `<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0">${enc(value)}</plist>\n`;
}

describe("live sources", () => {
  const SYM = "Library/Preferences/com.apple.symbolichotkeys.plist";

  it("reports symbolic hotkeys the OS turned back on, and their conflicts", () => {
    const fakeRepo = makeHome({ "home/dot_config/macos/run_onchange_after_set-hotkeys.sh.tmpl": "set_hotkey 60 0\nset_hotkey 61 0\nset_hotkey 64 1\n" });
    const home = makeHome({
      [SYM]: plist({ AppleSymbolicHotKeys: {
        60: { enabled: true, value: { type: "standard", parameters: [32, 49, 262144] } },
        64: { enabled: true, value: { type: "standard", parameters: [32, 49, 1048576] } },
        // What `defaults write -dict-add` leaves: enabled as the string "0".
        61: { enabled: "0", value: { type: "standard", parameters: [32, 49, 786432] } },
      } }),
      ".config/tmux/tmux.conf": "set -g prefix C-Space\n",
    });
    const { rows, coverage } = collect(home, {}, ["--repo", fakeRepo]);
    assert.equal(coverage["macOS live"].status, "partial");
    assert.match(coverage["macOS live"].detail, /id 60 \(Select previous input source\) is on, the script sets it off/);
    assert.ok(rows.some((r) => r.app === "macOS" && r.chord === "ctrl+space"));
    assert.doesNotMatch(coverage["macOS live"].detail, /id 61/);
    assert.equal(rows.some((r) => r.source === `~/${SYM}#id 61`), false);
    const { list } = conflicts(home, {}, ["--repo", fakeRepo]);
    assert.deepEqual(list.map((c) => [c.chord, c.status, [c.a.app, c.b.app].sort()]), [["ctrl+space", "confirmed", ["macOS", "tmux"]]]);
  });

  it("decodes app-pref shortcuts of installed apps only, never other values", () => {
    const apps = makeHome({
      "Example.app/Contents/Info.plist": plist({ CFBundleIdentifier: "com.example.app", CFBundleName: "Example" }),
      "CleanShot X.app/Contents/Info.plist": plist({ CFBundleIdentifier: "pl.maketheweb.cleanshotx", CFBundleName: "CleanShot X" }),
    });
    const home = makeHome({
      "Library/Preferences/com.example.app.plist": plist({
        KeyboardShortcuts_toggleThing: '{"carbonKeyCode":40,"carbonModifiers":6400}',
        globalHotkey: "Command-122",
        licenseKey: "AAAA-BBBB-CCCC",
        count: 42,
      }),
      "Library/Preferences/com.removed.app.plist": plist({ KeyboardShortcuts_x: '{"carbonKeyCode":40,"carbonModifiers":256}' }),
      "Library/Preferences/pl.maketheweb.cleanshotx.plist": plist({
        LAVAtakeArea: Buffer.from('{"carbonModifiers":768,"carbonKey":21}'),
        LAVAannotateArrow: Buffer.from('{"carbonModifiers":0,"carbonKey":0}'),
        LAVAstartVideoRecording: Buffer.from('{"carbonModifiers":0,"carbonKey":36}'),
        LAVAstartStopScrollingCapture: Buffer.from('{"carbonModifiers":0,"carbonKey":36}'),
      }),
      [CONTEXTS.replace("contexts", "cleanshotx")]: 'domain = "pl.maketheweb.cleanshotx"\n[values]\nLAVAtakeArea = { data = "00" }\n',
    });
    const env = { KEYBINDS_APP_DIRS: apps };
    const res = run(home, ["collect"], env);
    assert.doesNotMatch(res.stdout, /AAAA-BBBB/);
    const { rows, coverage } = collect(home, env);
    const pref = Object.fromEntries(rows.filter((r) => r.source.includes("Library/Preferences")).map((r) => [`${r.app}|${r.chord}`, r]));
    assert.equal(pref["Example|ctrl+alt+cmd+k"].action, "toggle thing");
    assert.equal(pref["Example|ctrl+alt+cmd+k"].layer, "global");
    assert.equal(pref["Example|cmd+f1"].action, "global");
    assert.equal(Object.keys(pref).some((k) => k.startsWith("com.removed")), false);
    assert.equal(pref["CleanShot X|shift+cmd+4"].managed, true);
    assert.equal(pref["CleanShot X|shift+cmd+4"].layer, "global");
    assert.deepEqual(pref["CleanShot X|a"].when, { app_in: ["pl.maketheweb.cleanshotx"], expr: "in-app context" });
    assert.match(coverage["App prefs"].detail, /CleanShot X, Example/);
    // Two overlay keys on return are CleanShot's to sort out.
    assert.deepEqual(conflicts(home, env).list, []);
  });

  it("leaves live sources out of the export", () => {
    const home = makeHome({ [SYM]: plist({ AppleSymbolicHotKeys: {} }), [TUNA]: "" });
    const res = spawnSync("python3", ["-I", cli, "export", "--repo", "none", "--context", `base=${home}`], { encoding: "utf8" });
    assert.equal(res.stderr, "");
    assert.doesNotMatch(res.stdout, /macOS live|App prefs/);
  });

  it("prints what changed since the last check", () => {
    const home = makeHome({ [HS]: 'hs.hotkey.bind({"cmd", "alt"}, "J", function() hs.alert.show("one") end)' });
    const first = run(home, ["check"]);
    assert.doesNotMatch(first.stdout, /since last check/);
    writeFileSync(path.join(home, HS), 'hs.hotkey.bind({"cmd", "alt"}, "K", function() hs.alert.show("two") end)');
    const second = run(home, ["check"]);
    assert.match(second.stdout, /since last check: \+1 -1/);
    assert.match(second.stdout, /\+ Hammerspoon: alt\+cmd\+k → /);
    assert.doesNotMatch(run(home, ["check"]).stdout, /since last check/);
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
      [INTENDED]: `[[intended]]\nchord = "cmd+\`"\napps = ["Hammerspoon", "Contexts"]\nreason = "testing"\n`,
    });
    const { list } = conflicts(home);
    const cmd = list.find((c) => c.chord === "cmd+`");
    assert.deepEqual([cmd.status, cmd.reason], ["intended", "testing"]);
  });

  it("skips Lua sources without failing when no interpreter is found", () => {
    const { [HS]: hs, [REX]: rex, [CONTEXTS]: ctx } = realFiles();
    const home = makeHome({ [HS]: hs, [REX]: rex, [CONTEXTS]: ctx });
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
