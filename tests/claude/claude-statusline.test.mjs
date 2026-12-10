/**
 * Tests for `claude-statusline` (home/dot_local/bin/executable_claude-statusline).
 */

import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const script = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../home/dot_local/bin/executable_claude-statusline",
);

let binDir;
let homeDir;

function writeStubWt(body) {
  const wt = path.join(binDir, "wt");
  writeFileSync(wt, `#!/bin/sh\n${body}\n`);
  chmodSync(wt, 0o755);
}

function runStatusline({ configDir, input = '{"workspace":{"current_dir":"/repo"}}', includeWt = true } = {}) {
  const env = {
    PATH: includeWt ? `${binDir}:/usr/bin:/bin` : "/usr/bin:/bin",
    HOME: homeDir,
  };
  if (configDir !== undefined) {
    env.CLAUDE_CONFIG_DIR = configDir;
  }
  const r = spawnSync("/bin/bash", [script], {
    env,
    input,
    encoding: "utf8",
  });
  return { code: r.status, out: r.stdout, err: r.stderr };
}

beforeEach(() => {
  const root = mkdtempSync(path.join(tmpdir(), "claude-statusline-"));
  binDir = path.join(root, "bin");
  homeDir = path.join(root, "home");
  mkdirSync(binDir, { recursive: true });
  mkdirSync(homeDir, { recursive: true });
  writeStubWt('input=$(cat); printf "\\033[0m repo  main  [%s]\\n" "$input"');
});

describe("claude-statusline", () => {
  it("renders T3 blue Personal badge and forwards stdin to wt", () => {
    const r = runStatusline({
      configDir: `${homeDir}/.config/claude/profiles/personal`,
      input: '{"model":"opus"}',
    });
    assert.equal(r.code, 0);
    assert.equal(
      r.out,
      '\x1b[1;38;2;255;255;255;48;2;37;99;235m Personal \x1b[0m \x1b[0m repo  main  [{"model":"opus"}]\n',
    );
  });

  it("handles trailing slash in CLAUDE_CONFIG_DIR", () => {
    const r = runStatusline({
      configDir: `${homeDir}/.config/claude/profiles/personal/`,
    });
    assert.equal(r.code, 0);
    assert.match(r.out, /48;2;37;99;235m Personal /);
  });

  it("renders Moov brand green badge with dark text for moov-team", () => {
    const r = runStatusline({
      configDir: `${homeDir}/.config/claude/profiles/moov-team`,
    });
    assert.equal(r.code, 0);
    assert.match(r.out, /38;2;0;0;0;48;2;119;214;86m Moov /);
  });

  it("renders neutral API badge for moov-api", () => {
    const r = runStatusline({
      configDir: `${homeDir}/.config/claude/profiles/moov-api`,
    });
    assert.equal(r.code, 0);
    assert.match(r.out, /48;2;82;82;91m API /);
  });

  it("renders red default badge when CLAUDE_CONFIG_DIR is unset or ~/.claude", () => {
    for (const configDir of [undefined, `${homeDir}/.claude`, `${homeDir}/.claude/`]) {
      const r = runStatusline({ configDir });
      assert.equal(r.code, 0);
      assert.match(r.out, /48;2;220;38;38m default /);
    }
  });

  it("uses profile basename for unknown profiles", () => {
    const r = runStatusline({
      configDir: `${homeDir}/.config/claude/profiles/sandbox-test`,
    });
    assert.equal(r.code, 0);
    assert.match(r.out, /48;2;82;82;91m sandbox-test /);
  });

  it("still outputs badge when wt is missing or fails", () => {
    const missing = runStatusline({
      configDir: `${homeDir}/.config/claude/profiles/personal`,
      includeWt: false,
    });
    assert.equal(missing.code, 0);
    assert.equal(missing.out, "\x1b[1;38;2;255;255;255;48;2;37;99;235m Personal \x1b[0m\n");

    writeStubWt("exit 1");
    const failing = runStatusline({
      configDir: `${homeDir}/.config/claude/profiles/personal`,
    });
    assert.equal(failing.code, 0);
    assert.equal(failing.out, "\x1b[1;38;2;255;255;255;48;2;37;99;235m Personal \x1b[0m\n");
  });
});
