-- Surfaces that bring their own (near pure-black) theme: let their background
-- show through instead of painting Catppuccin's base over it. T3 Code and Rex
-- set TERM_PROGRAM; REX_BLOCK survives a tmux/herdr nested inside Rex, where
-- TERM_PROGRAM becomes the multiplexer's. (Not REX_SESSION: Rex stopped setting
-- it in 0.1.0-preview.23.)
local own_bg = vim.env.TERM_PROGRAM == "t3code"
  or vim.env.TERM_PROGRAM == "rex"
  or vim.env.REX_BLOCK ~= nil

return {
  {
    "LazyVim/LazyVim",
    opts = {
      -- Not "catppuccin": nvim 0.12 ships a built-in colors/catppuccin.vim, and
      -- :colorscheme tries every .vim on 'rtp' before any .lua, so that name
      -- loads the built-in, which ignores the plugin opts below.
      colorscheme = "catppuccin-nvim",
    },
  },
  {
    "catppuccin",
    opts = {
      -- Follow the terminal's light/dark mode, matching Ghostty's
      -- `theme = dark:Catppuccin Mocha,light:Catppuccin Latte`. nvim detects the
      -- terminal background (OSC 11) and sets 'background'; "auto" maps it.
      flavour = "auto",
      background = { light = "latte", dark = "mocha" },
      transparent_background = own_bg,
      float = { transparent = own_bg, solid = false },
    },
  },
}
