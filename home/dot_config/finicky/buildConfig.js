// Pure factory for the Finicky config. All variant-specific values come in
// through `extras` so this file stays static and testable.

// Slack workspace subdomain → team ID, used to rewrite web links into
// slack:// deep links so they open in the desktop app. Subdomains not listed
// here fall through to the browser.
//
// The ID must be one the desktop app knows, or it brings Slack forward and
// silently drops the link. Take it from a link Slack itself handed off (open
// a permalink in the browser and let it bounce to the app), then:
//   rg -o 'Parsed arguments from deep link .*' ~/Library/Application\ Support/Slack/logs/default/webapp-console*.log
// Use the workspace's T... ID; the org's E... ID also works, but a T with the
// E's digits does not (that typo cost a day).
const SLACK_TEAM_IDS = {
  moovfinancial: "T01725HETGV",
  "moov-io": "TAG0V15PC",
};

// GitHub orgs whose PRs open as Linear reviews (lowercase). Linear's GitHub
// integration only reaches these; other PRs would load an empty review.
const LINEAR_REVIEW_ORGS = ["moovfinancial", "moov-io"];

export function buildConfig(extras) {
  const defaultBrowser = { name: extras.default_browser_name };
  if (extras.default_browser_profile) {
    defaultBrowser.profile = extras.default_browser_profile;
  }

  const handlers = [
    {
      match: "*.donotreply.biz*",
      browser: ({ urlString }) => {
        console.warn(`Finicky: blocked phishing-test link ${urlString}`);
        return null;
      },
    },
    {
      match: /zoom\.us\/join/,
      browser: "us.zoom.xos",
    },
    {
      match: ["music.apple.com*", "geo.music.apple.com*"],
      url: { protocol: "itmss" },
      browser: "Music",
    },
    {
      match: "https://discord.com/*",
      url: { protocol: "discord" },
      browser: "Discord",
    },
    {
      match: /meet\.google\.com\/.+/,
      browser: extras.meet_app_path,
    },
    {
      // linear:// deep links (the GitHub PR rewrite below makes them). The
      // app strips `linear.app/` and opens the rest as a path.
      match: (url) => url.protocol === "linear:",
      browser: "Linear",
    },
    {
      match: (url, options) => {
        if (url.host !== "linear.app") return false;
        if (url.search.includes("noRedirect=1")) return false;
        // Linear hands links it can't handle itself (e.g. OAuth consent for
        // local tools) to the browser; sending them back loops forever.
        const opener = options && options.opener;
        if (opener && opener.bundleId === "com.linear") return false;
        const nonWorkspacePaths =
          /^\/(docs|changelog|help|settings|login|signup|oauth|api|blog|integrations|customers|pricing|about|readme|method)(\/|$)/;
        return url.pathname !== "/" && !nonWorkspacePaths.test(url.pathname);
      },
      url: { protocol: "linear" },
      browser: "Linear",
    },
    {
      match: "*.notion.so/*",
      url: { protocol: "notion" },
      browser: "Notion",
    },
  ];

  if (extras.github_browser) {
    handlers.push({
      match: ["https://github.com/*", "http://github.com/*"],
      browser: extras.github_browser,
    });
  }

  if (extras.spacelift_browser) {
    handlers.push({
      match: "https://moovfinancial.app.spacelift.io/",
      browser: extras.spacelift_browser,
    });
  }

  if (extras.aws_console_browser) {
    // Console and sign-in hosts only (incl. regional and account-alias subdomains); docs/marketing stay in the default browser.
    handlers.push({
      match: (url) => /(^|\.)(console|signin)\.aws\.amazon\.com$/.test(url.host),
      browser: extras.aws_console_browser,
    });
  }

  if (extras.youtube_browser) {
    handlers.push({
      match: (url) => /(^|\.)youtube\.com$/.test(url.host) || url.host === "youtu.be",
      browser: extras.youtube_browser,
    });
  }

  if (extras.claude_personal_oauth && extras.claude_personal_oauth.org_uuid && extras.claude_personal_oauth.browser) {
    // Claude Code's `forceLoginOrgUUID` appends `orgUUID=<uuid>` to the OAuth authorize URL.
    const orgUuid = extras.claude_personal_oauth.org_uuid;
    handlers.push({
      match: (url) => {
        if (!/(^|\.)claude\.(ai|com)$/.test(url.host) && url.host !== "console.anthropic.com") return false;
        if (!url.pathname.includes("/oauth/")) return false;
        const query = url.search.slice(1);
        if (!query) return false;
        return query.split("&").some((param) => {
          const eq = param.indexOf("=");
          if (eq === -1) return false;
          return param.slice(0, eq) === "orgUUID" && decodeURIComponent(param.slice(eq + 1)) === orgUuid;
        });
      },
      browser: extras.claude_personal_oauth.browser,
    });
  }

  handlers.push({
    match: (url) => url.protocol === "slack:",
    browser: "/Applications/Slack.app",
  });

  return {
    defaultBrowser,
    // One file per launch in ~/Library/Logs/Finicky (path is hardcoded in
    // Finicky), which chezmoi symlinks to ~/.local/state/finicky/logs. Lines
    // are JSON; "URL received" and "Starting browser" show where a link went.
    options: { logRequests: true },
    handlers,
    // Finicky v4 hands rewriters a URL instance and only accepts a string, a
    // URL, or a legacy object with a string `host` back; anything else is
    // silently dropped. Return strings (or the url untouched).
    rewrite: [
      {
        // GitHub PR links open as reviews in the Linear app. Linear documents
        // swapping github.com for linear.review, which 302s to
        // linear.app/review/<same path>; the app's deep-link handler takes
        // linear://linear.app/review/<owner>/<repo>/pull/<n>. Only the PR
        // itself: subpages (/files, /checks) and comment anchors have no
        // Linear equivalent. Links opened by Linear ("Open in GitHub") or T3
        // Code stay on GitHub. A rewrite, not a handler `url`: Finicky v4
        // handlers only pick the browser.
        match: (url, options) => {
          if (url.host !== "github.com" && url.host !== "www.github.com") return false;
          const pr = url.pathname.match(/^\/([^/]+)\/[^/]+\/pull\/\d+(\/|$)/);
          if (!pr || !LINEAR_REVIEW_ORGS.includes(pr[1].toLowerCase())) return false;
          const opener = options && options.opener;
          const bundleId = (opener && opener.bundleId) || "";
          return bundleId !== "com.linear" && !bundleId.startsWith("com.t3tools.");
        },
        url: (url) => {
          const pr = url.pathname.match(/^\/([^/]+)\/([^/]+)\/pull\/(\d+)/);
          return `linear://linear.app/review/${pr[1]}/${pr[2]}/pull/${pr[3]}`;
        },
      },
      {
        match: (url) => url.search !== "",
        url: (url) => {
          const removeKeysStartingWith = ["utm_", "uta_"];
          const removeKeys = ["fbclid", "gclid"];

          const query = url.search.slice(1);
          const kept = query.split("&").filter((parameter) => {
            const key = parameter.split("=")[0];
            return !removeKeysStartingWith.some((prefix) => key.startsWith(prefix)) && !removeKeys.includes(key);
          });
          if (kept.length === query.split("&").length) return url;

          // Edit the string rather than searchParams, which would re-encode
          // the parameters we keep (and break signed URLs).
          const base = url.href.slice(0, url.href.indexOf("?"));
          return base + (kept.length ? "?" + kept.join("&") : "") + url.hash;
        },
      },
      {
        // https://<sub>.zoom.us/j/<id>?pwd=<pwd> → zoommtg://<sub>.zoom.us/join?confno=<id>&pwd=<pwd>,
        // which the handler above sends straight to the Zoom app.
        match: (url) => /(^|\.)zoom\.us$/.test(url.hostname) && /^\/j\/\d+/.test(url.pathname),
        url: (url) => {
          const id = url.pathname.match(/^\/j\/(\d+)/)[1];
          const pwd = url.search.match(/[?&]pwd=([^&]*)/);
          return `zoommtg://${url.host}/join?confno=${id}` + (pwd ? `&pwd=${pwd[1]}` : "");
        },
      },
      {
        // Slack rewrite from https://github.com/johnste/finicky/issues/96#issuecomment-844571182
        match: ["*.slack.com/*"],
        url: function (url) {
          const urlString = url.href;
          const subdomain = url.host.slice(0, -10);

          let team,
            patterns = {};
          if (subdomain != "app") {
            team = SLACK_TEAM_IDS[subdomain];
            if (!team) {
              console.warn(
                `Finicky: no Slack team ID configured for ${url.host}; opening in browser. ` +
                  `Add it to SLACK_TEAM_IDS in buildConfig.js to deep-link into the app.`,
              );
              return url;
            }

            // Numbered groups only: Finicky's JS engine (goja) leaves
            // match.groups undefined, so named groups throw at runtime.
            // Each pattern lists the deep-link field each group fills.
            if (subdomain.slice(-11) == ".enterprise") {
              patterns = {
                file: [[/\/files\/\w+\/(\w+)/, ["id"]]],
              };
            } else {
              patterns = {
                file: [[/\/messages\/\w+\/files\/(\w+)/, ["id"]]],
                team: [[/(?:\/messages\/\w+)?\/team\/(\w+)/, ["id"]]],
                channel: [[/\/(?:messages|archives)\/(\w+)(?:\/(p\d+))?/, ["id", "message"]]],
              };
            }
          } else {
            patterns = {
              file: [
                [/\/client\/(\w+)\/\w+\/files\/(\w+)/, ["team", "id"]],
                [/\/docs\/(\w+)\/(\w+)/, ["team", "id"]],
              ],
              team: [[/\/client\/(\w+)\/\w+\/user_profile\/(\w+)/, ["team", "id"]]],
              channel: [[/\/client\/(\w+)\/(\w+)(?:\/([\d.]+))?/, ["team", "id", "message"]]],
            };
          }

          for (let [host, host_patterns] of Object.entries(patterns)) {
            for (let [pattern, keys] of host_patterns) {
              let match = pattern.exec(url.pathname);
              if (match) {
                const groups = {};
                keys.forEach((key, i) => (groups[key] = match[i + 1]));

                let search = `team=${team || groups.team}`;

                if (groups.id) {
                  search += `&id=${groups.id}`;
                }

                // Undocumented, but the web client's handleParsedDeepLink
                // takes message (p-prefixed or dotted ts) and thread_ts.
                if (groups.message) {
                  let message = groups.message;
                  if (message.charAt(0) == "p") {
                    message = message.slice(1, 11) + "." + message.slice(11);
                  }
                  search += `&message=${message}`;
                }

                // Copied links to thread replies carry the parent's ts.
                const threadTs = url.search.match(/[?&]thread_ts=([\d.]+)/);
                if (groups.message && threadTs) {
                  search += `&thread_ts=${threadTs[1]}`;
                }

                const deepLink = `slack://${host}?${search}`;
                console.log(`Rewrote Slack URL ${urlString} to deep link ${deepLink}`);
                return deepLink;
              }
            }
          }

          return url;
        },
      },
    ],
  };
}
