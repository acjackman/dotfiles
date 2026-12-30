-- editmarks.nvim: scimax editmarks (@@+ins+@@ @@-del-@@ @@>comment<@@ @@~old|new~@@).
-- Installed here, set up per repo (like org.nvim): a notes repo's .nvim.lua loads it.
-- dev = true: uses the checkout in ~/dev/jackman when present (see dev in
-- config/lazy.lua), otherwise GitHub main.
return {
  {
    "acjackman/editmarks.nvim",
    branch = "main",
    lazy = true,
    dev = true,
    -- The repo's .nvim.lua calls setup(); personal defaults ride along by wrapping it
    -- (as in org.lua). A repo that sets author keeps its own.
    config = function()
      local em = require("editmarks")
      local setup = em.setup
      em.setup = function(opts)
        return setup(vim.tbl_deep_extend("keep", opts or {}, { author = "AJ" }))
      end
    end,
    -- Insert-mode keys under <C-g> (<C-e> is blink's hide-menu key). Insertion and
    -- comment call the plugin directly so they land at the real cursor, end of line too.
    keys = {
      {
        "<C-g>i",
        function()
          require("editmarks").insert()
        end,
        mode = "i",
        ft = "org",
        desc = "Editmarks: insertion at cursor",
      },
      {
        "<C-g>c",
        function()
          require("editmarks").comment()
        end,
        mode = "i",
        ft = "org",
        desc = "Editmarks: comment at cursor",
      },
      { "<C-g>n", "<C-o><Plug>(editmarks-next)", mode = "i", ft = "org", remap = true, desc = "Editmarks: next mark" },
      {
        "<C-g>p",
        "<C-o><Plug>(editmarks-prev)",
        mode = "i",
        ft = "org",
        remap = true,
        desc = "Editmarks: previous mark",
      },
      {
        "<C-g>a",
        "<C-o><Plug>(editmarks-accept)",
        mode = "i",
        ft = "org",
        remap = true,
        desc = "Editmarks: accept mark",
      },
      {
        "<C-g>r",
        "<C-o><Plug>(editmarks-reject)",
        mode = "i",
        ft = "org",
        remap = true,
        desc = "Editmarks: reject mark",
      },
    },
  },
}
