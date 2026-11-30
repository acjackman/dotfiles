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
  },
}
