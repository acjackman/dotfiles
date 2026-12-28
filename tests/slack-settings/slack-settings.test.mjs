/**
 * Tests for .chezmoi-hooks/slack-settings.py.
 *
 * Builds a fake HOME with Slack's root-state.json and web app console logs.
 * The script is report-only, so it must never run anything: PATH holds only
 * a dir of stubs that fail the test if called.
 */

import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const script = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../.chezmoi-hooks/slack-settings.py",
);

const python = spawnSync("python3", ["-c", "import sys; print(sys.executable)"], {
  encoding: "utf8",
}).stdout.trim();

let home, slack, env;

const state = (darwin) => writeFileSync(
  path.join(slack, "storage/root-state.json"),
  JSON.stringify({ settings: { runFromTray: true, ...(darwin && { darwin }) } }),
);

const sync = (pref) =>
  `[12/28/26, 12:52:36:814] info: [SLACKBOTMINI:SHORTCUT] Syncing OS shortcuts {"source":"boot","shortcutPref":"${pref}","isEnabled":true} \n`;

function log(name, text, mtime) {
  const p = path.join(slack, "logs/default", name);
  writeFileSync(p, text);
  if (mtime) utimesSync(p, mtime, mtime);
}

const run = () => spawnSync(python, ["-I", script], { env, encoding: "utf8" });

beforeEach(() => {
  home = mkdtempSync(path.join(tmpdir(), "slack-home-"));
  slack = path.join(home, "Library/Application Support/Slack");
  mkdirSync(path.join(slack, "storage"), { recursive: true });
  mkdirSync(path.join(slack, "logs/default"), { recursive: true });
  const bin = mkdtempSync(path.join(tmpdir(), "slack-bin-"));
  for (const name of ["osascript", "open", "pgrep", "pkill", "killall"]) {
    const p = path.join(bin, name);
    writeFileSync(p, "#!/bin/sh\necho \"ran $0\" >&2\nexit 99\n");
    chmodSync(p, 0o755);
  }
  env = { HOME: home, PATH: bin };
});

describe("slack-settings", () => {
  it("is silent when Slack isn't installed", () => {
    env.HOME = mkdtempSync(path.join(tmpdir(), "slack-empty-"));
    const r = run();
    assert.equal(r.status, 0, r.stderr);
    assert.equal(r.stderr + r.stdout, "");
  });

  it("is silent when both settings are off", () => {
    state({ showMacMenuBarIcon: false });
    log("webapp-console.log", sync("none"));
    const r = run();
    assert.equal(r.status, 0, r.stderr);
    assert.equal(r.stderr + r.stdout, "");
  });

  it("warns about the menu bar icon without touching Slack", () => {
    state({ showMacMenuBarIcon: true });
    const r = run();
    assert.equal(r.status, 0);
    assert.match(r.stderr, /menu bar icon is on/);
    assert.doesNotMatch(r.stderr, /ran /);
  });

  it("treats a missing key as on, Slack's default", () => {
    state({ showScrollBars: "Always" });
    assert.match(run().stderr, /menu bar icon is on/);
  });

  it("says nothing about the icon before Slack has saved settings", () => {
    writeFileSync(path.join(slack, "storage/root-state.json"), "{}");
    assert.equal(run().stderr, "");
  });

  it("warns about the global Slackbot Mini shortcut", () => {
    state({ showMacMenuBarIcon: false });
    log("webapp-console.log", sync("cmdShiftO"));
    const r = run();
    assert.equal(r.status, 0);
    assert.match(r.stderr, /Slackbot Mini shortcut is cmd\+shift\+O/);
    assert.doesNotMatch(r.stderr, /menu bar/);
  });

  it("uses the last line of the newest log", () => {
    state({ showMacMenuBarIcon: false });
    const old = new Date(Date.now() - 86_400_000);
    log("webapp-console1.log", sync("none"), old);
    log("webapp-console.log", sync("none") + "noise\n" + sync("ctrlCtrl"));
    assert.match(run().stderr, /double-press Control/);
  });

  it("falls back to an older log when the newest has no shortcut line", () => {
    state({ showMacMenuBarIcon: false });
    log("webapp-console1.log", sync("cmdShiftO"), new Date(Date.now() - 86_400_000));
    log("webapp-console.log", "nothing yet\n");
    assert.match(run().stderr, /cmd\+shift\+O/);
  });

  it("says nothing about the shortcut when no log mentions it", () => {
    state({ showMacMenuBarIcon: false });
    log("webapp-console.log", "boot\n");
    assert.equal(run().stderr, "");
  });
});
