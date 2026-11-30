return {
  "folke/which-key.nvim",
  opts = {
    spec = {
      mode = { "n" },
      { "<leader>n", group = "notes", icon = { icon = "⬣ ", color = "yellow" } },
      { "<leader>r", group = "run", icon = { icon = " ", color = "green" } },
      -- editmarks.nvim keys (buffer-local in org files); plugins leave group names to you
      { "<localleader>e", group = "editmarks" },
    },
  },
}
