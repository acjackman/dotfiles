return {
  {
    "mason-org/mason.nvim",
    -- Tools already on PATH (mise, Homebrew, Go) win; Mason fills the gaps.
    -- See "Tool resolution" in home/dot_config/nvim/CLAUDE.md in the chezmoi repo.
    opts = { PATH = "append" },
  },
}
