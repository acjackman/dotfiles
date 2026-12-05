return {
  {
    "snacks.nvim",
    -- stylua: ignore
    keys = {
      -- use <leader>n for notes
      { "<leader>n", false, mode = {"i", "n", "s"} },
      { "<leader>N", function() Snacks.notifier.show_history() end, desc = "Notification History" },
    },
  },
  -- Neovide draws the cmdline and messages itself (ext_cmdline/ext_messages),
  -- and noice refuses to run there, warning on every launch.
  { "folke/noice.nvim", cond = vim.g.neovide == nil },
}
