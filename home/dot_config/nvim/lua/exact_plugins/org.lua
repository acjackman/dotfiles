-- org.nvim: installed here, set up per repo. A notes repo's .nvim.lua (exrc) loads it
-- with that repo's options, so nothing org-specific runs elsewhere.

-- T3 Code thread links. T3 hands out two in-app forms that macOS can't open:
--   t3-context://v1/thread/thread_<threadId>   thread mentions in prompts
--   t3-thread://v2/<environmentId>/<threadId>  links from T3's thread tools
-- The app's registered deep link is t3code://threads/<environmentId>/<threadId>.
-- t3-context carries no environment, so it resolves against this machine's.
-- Saving an org file rewrites t3-thread links to the t3code form (exact);
-- t3-context links stay as written. The follow handlers open all three.
local function local_env()
  local f = io.open(vim.fn.expand("~/.t3/userdata/environment-id"))
  if not f then
    return nil
  end
  local env = vim.trim(f:read("*a"))
  f:close()
  return env ~= "" and env or nil
end

local function t3code_url(env, thread)
  return ("t3code://threads/%s/%s"):format(env, thread)
end

-- Rewrite every in-app thread link in `line`; returns the line unchanged when
-- there are none (or a t3-context link but no local environment).
local function rewrite_t3_links(line, env)
  line = line:gsub("t3%-thread://v2/([%w-]+)/([%w-]+)", t3code_url)
  if env then
    line = line:gsub("t3%-context://v1/thread/thread_([%w-]+)", function(id)
      return t3code_url(env, id)
    end)
  end
  return line
end

local function open_t3(scheme)
  return function(path)
    local url = rewrite_t3_links(scheme .. ":" .. path, local_env())
    if not url:match("^t3code:") then
      vim.notify(
        scheme .. ": can't open " .. path .. " (thread links only, needs T3 on this machine)",
        vim.log.levels.WARN
      )
      return
    end
    vim.ui.open(url)
  end
end

local link_types = {
  ["t3-context"] = open_t3("t3-context"),
  ["t3-thread"] = open_t3("t3-thread"),
  t3code = function(path)
    vim.ui.open("t3code:" .. path)
  end,
}

return {
  {
    "xheisenbugx/org.nvim",
    lazy = true,
    init = function()
      vim.api.nvim_create_autocmd("BufWritePre", {
        group = vim.api.nvim_create_augroup("user_org_t3_links", { clear = true }),
        pattern = "*.org",
        desc = "Rewrite T3 in-app thread links to t3code:// deep links",
        callback = function(ev)
          -- No env: only t3-thread links, which name their own environment,
          -- are rewritten. t3-context links lack one, so saving leaves them be
          -- rather than guess; following them still assumes this machine.
          local lines = vim.api.nvim_buf_get_lines(ev.buf, 0, -1, false)
          for i, line in ipairs(lines) do
            if line:find("t3%-thread:") then
              local new = rewrite_t3_links(line, nil)
              if new ~= line then
                vim.api.nvim_buf_set_lines(ev.buf, i - 1, i, false, { new })
              end
            end
          end
        end,
      })
    end,
    -- setup() comes from the repo's .nvim.lua. It replaces every option, so
    -- the link types above ride along by wrapping it; a repo that defines a
    -- type of the same name keeps its own.
    config = function()
      local org = require("org")
      local setup = org.setup
      org.setup = function(opts)
        opts = vim.deepcopy(opts or {})
        opts.links = opts.links or {}
        opts.links.types = vim.tbl_extend("keep", opts.links.types or {}, link_types)
        return setup(opts)
      end
    end,
  },
  -- completion in blink.cmp (LazyVim default)
  {
    "saghen/blink.cmp",
    optional = true,
    opts = {
      sources = {
        per_filetype = { org = { inherit_defaults = true, "org" } },
        providers = { org = { name = "Org", module = "org.completion.blink" } },
      },
    },
  },
  -- LazyVim's markdown extra loads render-markdown on `ft = org`, but it renders
  -- markdown only. Loading it on an org buffer makes lazy re-fire FileType, which
  -- runs org.nvim's b:undo_ftplugin and re-attaches: the startup folds are lost.
  {
    "MeanderingProgrammer/render-markdown.nvim",
    optional = true,
    ft = function(_, ft)
      return vim.tbl_filter(function(f)
        return f ~= "org"
      end, ft)
    end,
  },
  -- clock in the statusline, once a repo has set org.nvim up
  {
    "nvim-lualine/lualine.nvim",
    optional = true,
    opts = function(_, opts)
      table.insert(opts.sections.lualine_x, 1, {
        function()
          return package.loaded.org and require("org").statusline() or ""
        end,
      })
    end,
  },
}
