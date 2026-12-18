/**
 * Tests for the Finicky browser-routing config.
 *
 * Imports the static buildConfig() factory from the source tree and exercises
 * it against every fixture in ./fixtures/. No rendering required — fixtures
 * encode each variant's expected extras-shaped data, and the matrix of
 * (variant × assertions) covers both moov and non-moov paths in one run.
 */

import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

// Finicky exposes these globals — stub them so the factory can run.
globalThis.finicky = {
  notify() {},
  log() {},
};

import { buildConfig } from "../../home/dot_config/finicky/buildConfig.js";

// Machine-derived defaults: filled in by chezmoi at render time. Tests use
// stable stub values so fixtures don't need to spell out paths derived from
// the runner's HOME (which would force per-machine fixtures).
const machineStub = {
  meet_app_path: "/test-home/Applications/OpenMeetInChrome.app",
};

const fixturesDir = fileURLToPath(new URL("./fixtures/", import.meta.url));
const fixtures = readdirSync(fixturesDir)
  .filter((f) => f.endsWith(".json"))
  .map((f) => ({
    name: path.basename(f, ".json"),
    data: { ...machineStub, ...JSON.parse(readFileSync(path.join(fixturesDir, f), "utf8")) },
  }));

// ---------------------------------------------------------------------------
// Helpers: replicate Finicky v4's URL pipeline against a built config.
//
// Ported from the JS bundled in Finicky 4.2.2 (see Finicky.app's binary for
// matchWildcard, rewriteUrl, isLegacyURLObject). Matchers and rewriters get a
// real URL instance, and a rewriter must return a string, a URL, or a legacy
// object with a string `host` (and numeric-or-undefined `port`); anything else
// is silently ignored and the url passes through unchanged. Keep this faithful:
// a looser harness once let broken rewrites pass for months.
// ---------------------------------------------------------------------------

function matchWildcard(pattern, str) {
  if (!pattern.includes("*")) return pattern === str;
  const PLACEHOLDER = "\0";
  let escaped = pattern.replace(/\\\*/g, PLACEHOLDER).replace(/[.+?^${}()|[\]\\]/g, "\\$&");
  if (!/^\w+:/.test(pattern)) {
    if (!pattern.startsWith("*")) {
      escaped = `(?:https?:|ftp:|mailto:|file:|tel:|sms:|data:)?(?://)?${escaped}`;
    }
  } else {
    escaped = escaped.replace(/\//g, "\\/");
    if (escaped.endsWith("\\/\\/")) escaped += ".*";
  }
  const final = escaped.replace(/\*/g, ".*?").replace(new RegExp(PLACEHOLDER, "g"), "\\*");
  return new RegExp(`^${final}$`).test(str);
}

function isMatch(match, url, opener = null) {
  if (Array.isArray(match)) return match.some((m) => isMatch(m, url, opener));
  if (typeof match === "string") return match !== "" && matchWildcard(match, url.href);
  if (match instanceof RegExp) return match.test(url.href);
  if (typeof match === "function") return match(url, { opener });
  return false;
}

function isLegacyURLObject(o) {
  if (!o || typeof o !== "object") return false;
  const strOrUndef = (v) => typeof v === "string" || v === undefined;
  return (
    strOrUndef(o.username) &&
    typeof o.host === "string" &&
    strOrUndef(o.protocol) &&
    strOrUndef(o.pathname) &&
    strOrUndef(o.search) &&
    strOrUndef(o.password) &&
    (typeof o.port === "number" || o.port === undefined) &&
    strOrUndef(o.hash)
  );
}

function legacyURLObjectToString(o) {
  return `${o.protocol ? o.protocol.replace(":", "") : "https"}://${o.username}${o.password ? ":" + o.password : ""}${o.username || o.password ? "@" : ""}${o.host}${o.port ? ":" + o.port : ""}${o.pathname}${o.search ? "?" + o.search : ""}${o.hash ? "#" + o.hash : ""}`;
}

function rewriteUrl(rewrite, url, opener = null) {
  if (typeof rewrite === "string") return new URL(rewrite);
  if (typeof rewrite === "function") return rewriteUrl(rewrite(url, { opener }), url, opener);
  if (rewrite instanceof URL) return new URL(rewrite.href);
  if (isLegacyURLObject(rewrite)) return new URL(legacyURLObjectToString(rewrite));
  return url;
}

// Finicky passes the same { opener } to rewrite matchers and rewriters as
// to handlers.
function applyRewrites(config, urlString, opener = null) {
  let url = new URL(urlString);
  for (const r of config.rewrite ?? []) {
    if (isMatch(r.match, url, opener)) url = rewriteUrl(r.url, url, opener);
  }
  return url;
}

function resolveHandlerForUrl(config, url, opener = null) {
  return config.handlers.find((h) => isMatch(h.match, url, opener)) ?? null;
}

// Full pipeline, as Finicky runs it: rewrites first, then the first handler.
// `opener` mimics Finicky's { name, bundleId, path } for the launching app.
function resolveHandler(config, urlString, opener = null) {
  return resolveHandlerForUrl(config, applyRewrites(config, urlString, opener), opener);
}

function browserName(handler) {
  if (!handler) return null;
  const b = handler.browser;
  if (typeof b === "string") return b;
  if (typeof b === "object" && b.name) return b.name;
  if (typeof b === "function") return "<custom>";
  return null;
}

function routesTo(config, urlString, opener = null) {
  return browserName(resolveHandler(config, urlString, opener));
}

// ---------------------------------------------------------------------------
// Per-variant tests
// ---------------------------------------------------------------------------

for (const { name, data } of fixtures) {
  describe(`variant: ${name}`, () => {
    const config = buildConfig(data);

    describe("default browser", () => {
      it("uses fixture-specified browser name", () => {
        assert.equal(config.defaultBrowser.name, data.default_browser_name);
      });
      it("includes profile only when fixture sets one", () => {
        assert.equal(config.defaultBrowser.profile ?? null, data.default_browser_profile);
      });
    });

    describe("GitHub", () => {
      if (data.github_browser) {
        it("routes to fixture-specified browser/profile", () => {
          const h = resolveHandler(config, "https://github.com/moov-io/repo");
          assert.ok(h, "expected a handler match");
          assert.equal(h.browser.name, data.github_browser.name);
          assert.equal(h.browser.profile, data.github_browser.profile);
        });
      } else {
        it("falls through to default browser", () => {
          assert.equal(routesTo(config, "https://github.com/moov-io/repo"), null);
        });
      }
    });

    describe("Spacelift (moov)", () => {
      if (data.spacelift_browser) {
        it("routes to fixture-specified browser/profile", () => {
          const h = resolveHandler(config, "https://moovfinancial.app.spacelift.io/");
          assert.ok(h, "expected a handler match");
          assert.equal(h.browser.profile, data.spacelift_browser.profile);
        });
      } else {
        it("falls through to default browser", () => {
          assert.equal(routesTo(config, "https://moovfinancial.app.spacelift.io/"), null);
        });
      }
    });

    describe("AWS console (moov)", () => {
      const consoleUrls = [
        "https://console.aws.amazon.com/",
        "https://us-east-2.console.aws.amazon.com/directconnect/v2/home?region=us-east-2",
        "https://signin.aws.amazon.com/switchrole?account=469628882242&roleName=admin",
        "https://392555106407.signin.aws.amazon.com/console",
      ];
      for (const url of consoleUrls) {
        if (data.aws_console_browser) {
          it(`routes ${new URL(url).host} to fixture-specified browser/profile`, () => {
            const h = resolveHandler(config, url);
            assert.ok(h, "expected a handler match");
            assert.equal(h.browser.name, data.aws_console_browser.name);
            assert.equal(h.browser.profile, data.aws_console_browser.profile);
          });
        } else {
          it(`${new URL(url).host} falls through to default browser`, () => {
            assert.equal(routesTo(config, url), null);
          });
        }
      }
      it("leaves non-console aws.amazon.com pages alone", () => {
        assert.equal(routesTo(config, "https://docs.aws.amazon.com/cli/latest/"), null);
        assert.equal(routesTo(config, "https://aws.amazon.com/directconnect/"), null);
      });
    });

    describe("YouTube (moov)", () => {
      const youtubeUrls = [
        "https://www.youtube.com/watch?v=JQ9DVTD6fGw",
        "https://youtube.com/shorts/Ggb_1y9cSPI",
        "https://m.youtube.com/watch?v=JQ9DVTD6fGw",
        "https://music.youtube.com/watch?v=JQ9DVTD6fGw",
        "https://youtu.be/JQ9DVTD6fGw",
      ];
      for (const url of youtubeUrls) {
        if (data.youtube_browser) {
          it(`routes ${url} to fixture-specified browser/profile`, () => {
            const h = resolveHandler(config, url);
            assert.ok(h, "expected a handler match");
            assert.equal(h.browser.name, data.youtube_browser.name);
            assert.equal(h.browser.profile, data.youtube_browser.profile);
          });
        } else {
          it(`${url} falls through to default browser`, () => {
            assert.equal(routesTo(config, url), null);
          });
        }
      }
      it("leaves lookalike hosts alone", () => {
        assert.equal(routesTo(config, "https://notyoutube.com/watch"), null);
        assert.equal(routesTo(config, "https://example.com/?u=youtube.com"), null);
      });
    });

    describe("Claude personal OAuth (moov)", () => {
      const personalUuid = data.claude_personal_oauth?.org_uuid ?? "00000000-0000-0000-0000-000000000001";
      const otherUuid = "99999999-9999-9999-9999-999999999999";
      const oauthUrls = [
        `https://claude.com/cai/oauth/authorize?code=true&response_type=code&orgUUID=${personalUuid}`,
        `https://claude.ai/oauth/authorize?orgUUID=${personalUuid}&state=abc`,
      ];

      for (const url of oauthUrls) {
        if (data.claude_personal_oauth) {
          it(`routes ${new URL(url).host}${new URL(url).pathname} with personal orgUUID to Personal profile`, () => {
            const h = resolveHandler(config, url);
            assert.ok(h, "expected a handler match");
            assert.equal(h.browser.name, data.claude_personal_oauth.browser.name);
            assert.equal(h.browser.profile, data.claude_personal_oauth.browser.profile);
          });
        } else {
          it(`${new URL(url).host}${new URL(url).pathname} falls through to default browser`, () => {
            assert.equal(routesTo(config, url), null);
          });
        }
      }

      it("leaves other orgUUIDs, non-OAuth Claude pages, and non-Claude hosts alone", () => {
        assert.equal(
          routesTo(config, `https://claude.com/cai/oauth/authorize?orgUUID=${otherUuid}`),
          null,
        );
        assert.equal(
          routesTo(config, `https://claude.com/chat?orgUUID=${personalUuid}`),
          null,
        );
        assert.equal(
          routesTo(config, `https://evil.example.com/cai/oauth/authorize?orgUUID=${personalUuid}`),
          null,
        );
      });
    });

    // -- Variant-agnostic assertions, exercised against every variant -------

    describe("Linear", () => {
      const workspaceUrls = [
        "https://linear.app/moov/issue/INFRA-4513/add-per-app-team-vault-policies",
        "https://linear.app/moov/team/INFRA/all",
        "https://linear.app/moov/projects/all",
        "https://linear.app/moov/inbox",
      ];
      for (const url of workspaceUrls) {
        it(`opens ${url.replace("https://linear.app", "")} in Linear app`, () => {
          assert.equal(routesTo(config, url), "Linear");
        });
      }

      const browserUrls = [
        "https://linear.app/changelog/2026-02-13-advanced-filters",
        "https://linear.app/docs/some-doc",
        "https://linear.app/help",
        "https://linear.app/integrations/github",
        "https://linear.app/",
      ];
      for (const url of browserUrls) {
        it(`opens ${url.replace("https://linear.app", "") || "/"} in default browser`, () => {
          assert.notEqual(routesTo(config, url), "Linear");
        });
      }

      it("noRedirect=1 forces default browser even for workspace URLs", () => {
        assert.notEqual(
          routesTo(config, "https://linear.app/moov/issue/INFRA-100?noRedirect=1"),
          "Linear",
        );
      });

      // Linear hands links it can't handle (e.g. OAuth consent for local
      // tools) to the browser; bouncing them back loops forever.
      const linearOpener = { name: "Linear", bundleId: "com.linear", path: "/Applications/Linear.app" };

      it("never routes links opened by the Linear app back to Linear", () => {
        assert.notEqual(
          routesTo(config, "https://linear.app/moov/issue/INFRA-4513", linearOpener),
          "Linear",
        );
      });

      it("still routes workspace links from other apps to Linear", () => {
        const slack = { name: "Slack", bundleId: "com.tinyspeck.slackmacgap", path: "/Applications/Slack.app" };
        assert.equal(routesTo(config, "https://linear.app/moov/issue/INFRA-4513", slack), "Linear");
      });

      describe("GitHub pull requests", () => {
        const slack = { name: "Slack", bundleId: "com.tinyspeck.slackmacgap", path: "/Applications/Slack.app" };
        const t3 = { name: "T3 Code (Nightly)", bundleId: "com.t3tools.t3code", path: "/Applications/T3 Code (Nightly).app" };
        const target = "linear://linear.app/review/moovfinancial/infra/pull/55725";
        const prUrls = [
          "https://github.com/moovfinancial/infra/pull/55725",
          "https://github.com/moovfinancial/infra/pull/55725/files",
          "https://github.com/moovfinancial/infra/pull/55725#discussion_r123",
          "https://www.github.com/moovfinancial/infra/pull/55725",
        ];
        for (const url of prUrls) {
          it(`rewrites ${url.replace("https://", "")} from Slack to its Linear review`, () => {
            assert.equal(applyRewrites(config, url, slack).href, target);
          });
        }

        it("opens the Linear review in the Linear app", () => {
          assert.equal(routesTo(config, prUrls[0], slack), "Linear");
        });

        it("rewrites PRs from any other app (or no opener) too", () => {
          assert.equal(applyRewrites(config, prUrls[0], null).href, target);
        });

        it("leaves PR links opened by Linear or T3 Code on GitHub", () => {
          assert.equal(applyRewrites(config, prUrls[0], linearOpener).href, prUrls[0]);
          assert.equal(applyRewrites(config, prUrls[0], t3).href, prUrls[0]);
        });

        it("leaves non-PR GitHub pages alone", () => {
          for (const url of [
            "https://github.com/moovfinancial/infra",
            "https://github.com/moovfinancial/infra/pulls",
            "https://github.com/moovfinancial/infra/issues/12",
            "https://github.com/moovfinancial/infra/pull/new/some-branch",
            "https://gist.github.com/x/pull/1",
          ]) {
            assert.equal(applyRewrites(config, url, slack).href, url, url);
          }
        });

        it("rewrites PRs in moov-io too, case-insensitively", () => {
          assert.equal(
            applyRewrites(config, "https://github.com/moov-io/ach/pull/42", slack).href,
            "linear://linear.app/review/moov-io/ach/pull/42",
          );
          assert.equal(
            applyRewrites(config, "https://github.com/MoovFinancial/infra/pull/7", slack).href,
            "linear://linear.app/review/MoovFinancial/infra/pull/7",
          );
        });

        it("leaves PRs in other orgs on GitHub", () => {
          for (const url of [
            "https://github.com/acjackman/dotfiles/pull/12",
            "https://github.com/moov-io-fork/ach/pull/1",
            "https://github.com/cli/cli/pull/9000",
          ]) {
            assert.equal(applyRewrites(config, url, slack).href, url, url);
          }
        });
      });

      it("opens OAuth authorize links in the browser", () => {
        assert.notEqual(
          routesTo(config, "https://linear.app/oauth/authorize?response_type=code&client_id=x&redirect_uri=http%3A%2F%2Flocalhost%3A47653%2Fcallback"),
          "Linear",
        );
      });
    });

    describe("Google Meet", () => {
      it("routes meet links to OpenMeetInChrome app", () => {
        const b = routesTo(config, "https://meet.google.com/abc-defg-hij");
        assert.ok(b && b.includes("OpenMeetInChrome"), `expected OpenMeetInChrome, got ${b}`);
      });

      it("does not match bare meet.google.com", () => {
        const b = routesTo(config, "https://meet.google.com/");
        assert.ok(!b || !b.includes("OpenMeetInChrome"));
      });
    });

    describe("Zoom", () => {
      it("routes zoom join links", () => {
        assert.equal(routesTo(config, "https://zoom.us/join"), "us.zoom.xos");
      });

      const meetingUrl = "https://honeycomb.zoom.us/j/94708598983?pwd=bfPHZN0CAk3igZg9i1yXyf1KHb8vaG#success";

      it("rewrites /j/ meeting links to a zoommtg:// join link", () => {
        assert.equal(
          applyRewrites(config, meetingUrl).href,
          "zoommtg://honeycomb.zoom.us/join?confno=94708598983&pwd=bfPHZN0CAk3igZg9i1yXyf1KHb8vaG",
        );
      });

      it("rewrites /j/ links without a password", () => {
        assert.equal(
          applyRewrites(config, "https://zoom.us/j/123456789").href,
          "zoommtg://zoom.us/join?confno=123456789",
        );
      });

      it("opens /j/ meeting links in the Zoom app", () => {
        assert.equal(routesTo(config, meetingUrl), "us.zoom.xos");
      });
    });

    describe("Tracking parameters", () => {
      it("strips utm_*, uta_*, fbclid and gclid, keeping the rest", () => {
        const out = applyRewrites(config, "https://example.com/a?utm_source=x&id=7&fbclid=y&uta_z=1&gclid=q#frag");
        assert.equal(out.href, "https://example.com/a?id=7#frag");
      });

      it("leaves urls without a query alone", () => {
        assert.equal(applyRewrites(config, "https://example.com/a#frag").href, "https://example.com/a#frag");
      });
    });

    describe("Discord", () => {
      it("routes discord links", () => {
        assert.equal(routesTo(config, "https://discord.com/channels/123"), "Discord");
      });
    });

    describe("Notion", () => {
      it("routes notion links", () => {
        assert.equal(routesTo(config, "https://www.notion.so/some-page"), "Notion");
      });
    });

    describe("Apple Music", () => {
      it("routes music.apple.com links", () => {
        assert.equal(routesTo(config, "https://music.apple.com/album/123"), "Music");
      });
    });

    describe("Phishing blocker", () => {
      it("catches donotreply.biz links", () => {
        const handler = resolveHandler(config, "https://evil.donotreply.biz/click");
        assert.ok(handler, "should match phishing handler");
      });
    });

    describe("Slack deep links", () => {
      const archiveUrl = "https://moovfinancial.slack.com/archives/C0C87GFP7FB/p1793928544213189";

      it("rewrites a moovfinancial message link to a slack:// deep link", () => {
        assert.equal(
          applyRewrites(config, archiveUrl).href,
          "slack://channel?team=T01725HETGV&id=C0C87GFP7FB&message=1793928544.213189",
        );
      });

      it("routes the rewritten deep link to the Slack app", () => {
        assert.equal(routesTo(config, archiveUrl), "/Applications/Slack.app");
      });

      it("carries thread_ts for links to thread replies", () => {
        const out = applyRewrites(config, `${archiveUrl}?thread_ts=1793928000.000100&cid=C0C87GFP7FB`);
        assert.equal(
          out.href,
          "slack://channel?team=T01725HETGV&id=C0C87GFP7FB&message=1793928544.213189&thread_ts=1793928000.000100",
        );
      });

      it("rewrites a channel link without a message", () => {
        const out = applyRewrites(config, "https://moovfinancial.slack.com/archives/C037430LC69");
        assert.equal(out.href, "slack://channel?team=T01725HETGV&id=C037430LC69");
      });

      it("rewrites app.slack.com client links with their team and message", () => {
        const out = applyRewrites(config, "https://app.slack.com/client/T01725HETGV/C037430LC69/1781120745.904239");
        assert.equal(out.href, "slack://channel?team=T01725HETGV&id=C037430LC69&message=1781120745.904239");
      });

      it("rewrites app.slack.com file links", () => {
        const out = applyRewrites(config, "https://app.slack.com/client/T01725HETGV/C1/files/F123");
        assert.equal(out.href, "slack://file?team=T01725HETGV&id=F123");
      });

      it("leaves unknown workspaces for the browser", () => {
        const out = applyRewrites(config, "https://nope.slack.com/archives/C1/p1700000000000000");
        assert.equal(out.protocol, "https:");
      });
    });

    describe("Options", () => {
      it("logs requests to disk", () => {
        assert.equal(config.options?.logRequests, true);
      });
    });

    describe("Default fallthrough", () => {
      it("unmatched URLs fall through to default", () => {
        assert.equal(routesTo(config, "https://example.com/something"), null);
      });
    });
  });
}

// ---------------------------------------------------------------------------
// Finicky runs the config in goja, not V8. Node can't catch goja's gaps, so
// guard the known ones at the source level.
// ---------------------------------------------------------------------------

describe("goja compatibility", () => {
  const source = readFileSync(
    fileURLToPath(new URL("../../home/dot_config/finicky/buildConfig.js", import.meta.url)),
    "utf8",
  );

  it("uses no named capture groups (goja leaves match.groups undefined)", () => {
    assert.doesNotMatch(source, /\(\?<[A-Za-z_$]/);
  });
});
