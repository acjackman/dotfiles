/**
 * Tests for the `rex` wrapper (home/dot_local/bin/executable_rex).
 *
 * Builds a fake HOME and a fake Rex.app whose `rex` binaries are shell stubs
 * that print their own label and arguments, then checks which one the wrapper
 * runs and what it refuses when Versions/Current lags the app's own copy.
 */

import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const wrapper = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../home/dot_local/bin/executable_rex",
);

const plist = (build) => `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>CFBundleShortVersionString</key>
	<string>9.9.9</string>
	<key>CFBundleVersion</key>
	<string>${build}</string>
</dict>
</plist>
`;

// A bundle with Contents/Info.plist and a stub Contents/MacOS/rex.
function bundle(dir, label, build) {
  mkdirSync(path.join(dir, "Contents/MacOS"), { recursive: true });
  if (build !== undefined) writeFileSync(path.join(dir, "Contents/Info.plist"), plist(build));
  const bin = path.join(dir, "Contents/MacOS/rex");
  writeFileSync(bin, `#!/bin/sh\necho "${label} $*"\n`);
  chmodSync(bin, 0o755);
}

let home, app;
const current = () =>
  path.join(home, "Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app");
const helper = () => path.join(app, "Contents/Helpers/Rex Server.rex");

function rex(...args) {
  const r = spawnSync("/bin/sh", [wrapper, ...args], {
    env: { PATH: "/usr/bin:/bin", HOME: home, REX_APP: app },
    encoding: "utf8",
  });
  return { code: r.status, out: r.stdout.trim(), err: r.stderr.trim() };
}

beforeEach(() => {
  const root = mkdtempSync(path.join(tmpdir(), "rex-wrapper-"));
  home = path.join(root, "home");
  app = path.join(root, "Rex.app");
});

describe("rex wrapper", () => {
  it("runs Current when it matches the app", () => {
    bundle(current(), "current", "2275");
    bundle(helper(), "helper", "2275");
    assert.deepEqual(rex("ls"), { code: 0, out: "current ls", err: "" });
  });

  it("falls back to the app's copy when Current is missing", () => {
    bundle(helper(), "helper", "2275");
    assert.deepEqual(rex("ls"), { code: 0, out: "helper ls", err: "" });
  });

  it("fails with 127 when Rex isn't installed", () => {
    const r = rex("ls");
    assert.equal(r.code, 127);
    assert.match(r.err, /not installed/);
  });

  describe("when Current lags the app", () => {
    beforeEach(() => {
      bundle(current(), "current", "2116");
      bundle(helper(), "helper", "2275");
    });

    it("warns and turns off autostart for ordinary commands", () => {
      const r = rex("ls");
      assert.equal(r.code, 0);
      assert.equal(r.out, "current --autostart=false ls");
      assert.match(r.err, /2116.*2275/);
    });

    for (const args of [
      ["server", "start"],
      ["server", "run"],
      ["-v", "server", "start", "--restore=false"],
    ]) {
      it(`refuses \`rex ${args.join(" ")}\``, () => {
        const r = rex(...args);
        assert.equal(r.code, 1);
        assert.equal(r.out, "");
        assert.match(r.err, /quit Rex\.app/);
      });
    }

    it("still allows `rex server stop`, the first step of the fix", () => {
      assert.equal(rex("server", "stop").out, "current --autostart=false server stop");
    });

    it("lets a remote server start through (-S/--server)", () => {
      assert.equal(rex("-S", "box", "server", "start").code, 0);
      assert.equal(rex("--server=box", "server", "start").code, 0);
    });
  });

  it("skips the check when a build number can't be read", () => {
    bundle(current(), "current", undefined);
    bundle(helper(), "helper", "2275");
    assert.deepEqual(rex("server", "start"), { code: 0, out: "current server start", err: "" });
  });
});
