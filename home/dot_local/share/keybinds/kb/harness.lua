-- Keybind extraction harness: runs a Hammerspoon or Rex config against a mock
-- API and prints every binding it registers as JSON lines.
--
--   lua harness.lua hammerspoon|rex <config.lua>
--
-- The config runs in a sandbox: no real io, os.execute, require or dofile, so
-- it can't touch the filesystem or start processes. Unknown API calls return
-- an inert proxy. After the config loads, each hotkey's callbacks are invoked
-- (still sandboxed) to record what they do: launch an app, send a keystroke,
-- enter or exit a modal. Written for the Lua 5.1 subset so it runs under
-- lua5.4, luajit and `nvim -l`.

local unpack = table.unpack or unpack
local mode, path = arg[1], arg[2]

-- JSON encoding -------------------------------------------------------------

local function is_array(t)
  local n = 0
  for _ in pairs(t) do
    n = n + 1
  end
  for i = 1, n do
    if t[i] == nil then
      return false
    end
  end
  return true
end

local function encode(v)
  local tv = type(v)
  if tv == "nil" then
    return "null"
  elseif tv == "boolean" then
    return v and "true" or "false"
  elseif tv == "number" then
    return string.format("%.14g", v)
  elseif tv == "string" then
    return '"'
      .. v:gsub('[%c"\\]', function(c)
        local map = { ['"'] = '\\"', ["\\"] = "\\\\", ["\n"] = "\\n", ["\t"] = "\\t", ["\r"] = "\\r" }
        return map[c] or string.format("\\u%04x", c:byte())
      end)
      .. '"'
  elseif tv == "table" then
    local out = {}
    if is_array(v) then
      for _, x in ipairs(v) do
        out[#out + 1] = encode(x)
      end
      return "[" .. table.concat(out, ",") .. "]"
    end
    for k, x in pairs(v) do
      if type(k) == "string" then
        out[#out + 1] = encode(k) .. ":" .. encode(x)
      end
    end
    table.sort(out)
    return "{" .. table.concat(out, ",") .. "}"
  end
  return '"<' .. tv .. '>"'
end

local function emit(t)
  io.stdout:write(encode(t), "\n")
end

-- Recording -----------------------------------------------------------------

local effects = nil -- list being filled while a callback runs
local externals = {}
local externals_bound = {}

local function record(e)
  if effects then
    effects[#effects + 1] = e
  end
end

-- Plain data only: drops proxies, functions and objects.
local function plain(v, depth)
  depth = depth or 0
  local tv = type(v)
  if tv == "string" or tv == "number" or tv == "boolean" then
    return v
  elseif tv == "table" and getmetatable(v) == nil and depth < 3 then
    local out = {}
    for k, x in pairs(v) do
      out[k] = plain(x, depth + 1)
    end
    return out
  end
  return nil
end

local proxy_mt = {}
local function proxy(name)
  return setmetatable({ __name = name }, proxy_mt)
end
proxy_mt.__index = function(t, k)
  local p = proxy(rawget(t, "__name") .. "." .. tostring(k))
  rawset(t, k, p)
  return p
end
proxy_mt.__call = function(self, ...)
  local args = {}
  for i = 1, select("#", ...) do
    local a = plain((select(i, ...)))
    if a ~= nil then
      args[#args + 1] = a
    end
  end
  record({ t = "call", path = rawget(self, "__name"), args = args })
  return proxy(rawget(self, "__name") .. "()")
end
proxy_mt.__concat = function(a, b)
  return tostring(type(a) == "table" and "<proxy>" or a) .. tostring(type(b) == "table" and "<proxy>" or b)
end
proxy_mt.__tostring = function(self)
  return "<" .. rawget(self, "__name") .. ">"
end
for _, op in ipairs({ "__add", "__sub", "__mul", "__div", "__mod", "__unm", "__pow" }) do
  proxy_mt[op] = function()
    return 0
  end
end
proxy_mt.__len = function()
  return 0
end

local function caller_line()
  -- level 1 = this function, 2 = API function, 3 = the config
  local info = debug.getinfo(3, "Sl")
  if info and info.source == "@config" then
    return info.currentline
  end
  return nil
end

-- The external file (dofile/require target) a call came from, if not the config.
local function caller_file()
  local info = debug.getinfo(3, "Sl")
  if info and info.source ~= "@config" and info.source:sub(1, 5) == "@ext:" then
    return info.source:sub(6) .. ":" .. tostring(info.currentline)
  end
  return nil
end

local function as_list(mods)
  if type(mods) == "string" then
    return { mods }
  elseif type(mods) == "table" and getmetatable(mods) == nil then
    local out = {}
    for _, m in ipairs(mods) do
      out[#out + 1] = tostring(m)
    end
    return out
  end
  return {}
end

-- Hammerspoon mock -----------------------------------------------------------

local hotkeys, modals, is_hotkey = {}, {}, {}
-- RecursiveBinder menus: the function recursiveBind returns → its key tree.
local rb_trees = setmetatable({}, { __mode = "k" })

local function new_hotkey(line, modal, enabled, mods, key, a, b, c, d)
  local msg
  if type(a) == "string" then
    msg, a, b, c = a, b, c, d
  end
  local hk = {
    mods = as_list(mods),
    key = tostring(key),
    line = line,
    modal = modal,
    enabled = enabled,
    message = msg,
    pressed = a,
    released = b,
    rep = c,
  }
  function hk:enable()
    self.enabled = true
    return self
  end
  function hk:disable()
    self.enabled = false
    return self
  end
  function hk:delete()
    self.enabled = false
  end
  hotkeys[#hotkeys + 1] = hk
  is_hotkey[hk] = true
  return hk
end

local function new_modal(line, mods, key)
  local m = { __modal_id = #modals + 1, line = line }
  modals[#modals + 1] = m
  function m:bind(bmods, bkey, a, b, c, d)
    new_hotkey(caller_line(), self.__modal_id, true, bmods, bkey, a, b, c, d)
    return self
  end
  function m:enter()
    record({ t = "enter", modal = self.__modal_id })
    if type(rawget(self, "entered")) == "function" then
      pcall(self.entered, self)
    end
    return self
  end
  function m:exit()
    record({ t = "exit", modal = self.__modal_id })
    return self
  end
  if key ~= nil then
    local entry = new_hotkey(line, nil, true, mods, key, function()
      m:enter()
    end)
    entry.entry_for = m.__modal_id
  end
  return m
end

local function hammerspoon_env()
  local hs = proxy("hs")
  local hotkey = {}
  function hotkey.bind(mods, key, a, b, c, d)
    return new_hotkey(caller_line(), nil, true, mods, key, a, b, c, d)
  end
  function hotkey.new(mods, key, a, b, c, d)
    return new_hotkey(caller_line(), nil, false, mods, key, a, b, c, d)
  end
  hotkey.modal = {
    new = function(mods, key)
      return new_modal(caller_line(), mods, key)
    end,
  }
  rawset(hs, "hotkey", hotkey)
  rawset(hs.eventtap, "keyStroke", function(mods, key)
    record({ t = "keystroke", mods = as_list(mods), key = tostring(key) })
  end)
  rawset(hs.eventtap, "new", function()
    externals[#externals + 1] = { kind = "eventtap", line = caller_line() }
    return proxy("eventtap")
  end)
  rawset(hs.application, "launchOrFocus", function(name)
    record({ t = "launch", app = plain(name) })
  end)
  local spoons = proxy("spoon")
  rawset(hs, "loadSpoon", function(name)
    name = tostring(name)
    local line = caller_line()
    -- Read the Spoon's own code (outside the sandbox) to see if it can bind keys.
    local dir = path:match("^(.*)/[^/]*$") or "."
    local fh = io.open(dir .. "/Spoons/" .. name .. ".spoon/init.lua", "r")
    local text = fh and fh:read("*a") or nil
    if fh then
      fh:close()
    end
    local binds = text and (text:find("hs%.hotkey") or text:find("hs%.eventtap") or text:find("bindHotkeys")) and true
    local s = proxy("spoon." .. name)
    if name == "RecursiveBinder" then
      binds, text = false, text or "" -- modelled below
      rawset(s, "singleKey", function(key, label)
        key = tostring(key)
        if key:match("^%u$") then
          return { { "shift" }, key:lower(), plain(label) }
        end
        return { {}, key, plain(label) }
      end)
      rawset(s, "recursiveBind", function(tree)
        local fn = function() end
        rb_trees[fn] = tree
        return fn
      end)
    end
    rawset(s, "bindHotkeys", function(self, mapping)
      local l = caller_line()
      for action, spec in pairs(type(mapping) == "table" and mapping or {}) do
        if type(spec) == "table" and spec[2] ~= nil then
          local hk = new_hotkey(l, nil, true, spec[1], spec[2])
          hk.label = name .. ": " .. tostring(action)
        end
      end
      externals_bound[name] = true
      return self
    end)
    externals[#externals + 1] = { kind = "spoon", name = name, line = line, found = text ~= nil, binds = binds }
    rawset(spoons, name, s)
    return s
  end)
  return { hs = hs, spoon = spoons }
end

-- Rex mock ------------------------------------------------------------------

local rex_binds, rex_modes, rex_actions = {}, {}, {}

local function rex_env()
  local rex = proxy("rex")
  rawset(rex, "bind", function(keys, action, args)
    local b = { keys = tostring(keys), line = caller_line(), file = caller_file(), args = plain(args) }
    if type(action) == "string" then
      b.action = action
    else
      b.callback = true
    end
    rex_binds[#rex_binds + 1] = b
  end)
  rawset(rex, "mode", function(name, opts)
    rex_modes[#rex_modes + 1] = { name = tostring(name), opts = plain(opts) }
  end)
  rawset(rex, "action", function(spec)
    if type(spec) == "table" then
      rex_actions[#rex_actions + 1] = { name = plain(spec.name), title = plain(spec.title) }
    end
  end)
  return { rex = rex }
end

-- Sandbox -------------------------------------------------------------------

local function sandbox(extra)
  local env = {
    ipairs = ipairs,
    pairs = pairs,
    next = next,
    type = type,
    tostring = tostring,
    tonumber = tonumber,
    select = select,
    pcall = pcall,
    error = error,
    assert = assert,
    unpack = unpack,
    setmetatable = setmetatable,
    getmetatable = getmetatable,
    rawget = rawget,
    rawset = rawset,
    string = string,
    table = table,
    math = math,
    print = function() end,
    os = {
      getenv = function(k)
        if k == "HOME" then
          return "/HOME"
        end
        return nil
      end,
      date = os.date,
      time = os.time,
      clock = os.clock,
      execute = function(cmd)
        record({ t = "exec", cmd = tostring(cmd) })
        return 0
      end,
    },
    io = {
      open = function()
        return nil, "sandboxed"
      end,
      write = function() end,
    },
    require = function(name)
      externals[#externals + 1] = { kind = "require", name = tostring(name), line = caller_line() }
      return proxy("require(" .. tostring(name) .. ")")
    end,
    dofile = function(name)
      externals[#externals + 1] = { kind = "dofile", name = tostring(name), line = caller_line() }
      return proxy("dofile")
    end,
  }
  env._G = env
  -- Run dofile/require targets that exist, in this same sandbox, so their
  -- binds count; anything missing stays an external the source reports.
  local dir = path:match("^(.*)/[^/]*$") or "."
  local loaded = {}
  -- KEYBINDS_ROOT confines dofile/require to one tree (the export sets it to
  -- the rendered home), so files installed on this machine, like a Homebrew
  -- plugin, can't change the output: CI doesn't have them.
  local root = os.getenv("KEYBINDS_ROOT")
  local function run_file(kind, name, file, line)
    if file and root and root ~= "" and file:sub(1, #root + 1) ~= root .. "/" then
      file = nil
    end
    local fh = file and io.open(file, "r")
    if not fh then
      externals[#externals + 1] = { kind = kind, name = tostring(name), line = line }
      return proxy(kind .. "(" .. tostring(name) .. ")")
    end
    local code = fh:read("*a"):gsub("^#[^\n]*", "--")
    fh:close()
    local f, err
    if setfenv and loadstring then
      f, err = loadstring(code, "@ext:" .. file)
      if f then
        setfenv(f, env)
      end
    else
      f, err = load(code, "@ext:" .. file, "t", env)
    end
    local ok, res = false, err
    if f then
      ok, res = pcall(f)
    end
    if not ok then
      externals[#externals + 1] = { kind = kind, name = tostring(name), line = line, error = tostring(res) }
      return proxy(kind .. "(" .. tostring(name) .. ")")
    end
    return res == nil and true or res
  end
  env.dofile = function(name)
    name = tostring(name)
    return run_file("dofile", name, name:sub(1, 1) == "/" and name or (dir .. "/" .. name), caller_line())
  end
  env.require = function(name)
    name = tostring(name)
    local line = caller_line()
    if loaded[name] == nil then
      local rel = name:gsub("%.", "/")
      local file
      for _, cand in ipairs({ dir .. "/" .. rel .. ".lua", dir .. "/lua/" .. rel .. ".lua" }) do
        local fh = io.open(cand, "r")
        if fh then
          fh:close()
          file = cand
          break
        end
      end
      loaded[name] = run_file("require", name, file, line)
    end
    return loaded[name]
  end
  for k, v in pairs(extra) do
    env[k] = v
  end
  return env
end

local function load_config(src, env)
  -- A leading "#" line (Hammerspoon's mode line) is a syntax error in a chunk.
  src = src:gsub("^#[^\n]*", "--")
  if setfenv and loadstring then
    local f, err = loadstring(src, "@config")
    if not f then
      return nil, err
    end
    setfenv(f, env)
    return f
  end
  return load(src, "@config", "t", env)
end

local function run_callback(fn)
  if type(fn) ~= "function" then
    return nil
  end
  effects = {}
  local ok, err = pcall(fn)
  local out = effects
  effects = nil
  if not ok then
    out[#out + 1] = { t = "error", msg = tostring(err) }
  end
  return out
end

-- Main ----------------------------------------------------------------------

local fh, ferr = io.open(path, "r")
if not fh then
  emit({ type = "error", msg = "cannot read config: " .. tostring(ferr) })
  os.exit(2)
end
local src = fh:read("*a")
fh:close()

local env = sandbox(mode == "rex" and rex_env() or hammerspoon_env())
local chunk, err = load_config(src, env)
if not chunk then
  emit({ type = "error", msg = tostring(err) })
  os.exit(2)
end
local ok, rerr = pcall(chunk)
if not ok then
  emit({ type = "warning", msg = "config raised: " .. tostring(rerr) })
end

for _, e in ipairs(externals) do
  e.type = "external"
  e.bound = externals_bound[e.name] or nil
  emit(e)
end

if mode == "rex" then
  for _, b in ipairs(rex_binds) do
    b.type = "bind"
    emit(b)
  end
  for _, m in ipairs(rex_modes) do
    m.type = "mode"
    emit(m)
  end
  for _, a in ipairs(rex_actions) do
    a.type = "action"
    emit(a)
  end
  os.exit(0)
end

-- Name each modal after the global it's stored in.
for name, v in pairs(env) do
  if type(v) == "table" and getmetatable(v) == nil and rawget(v, "__modal_id") then
    v.__name = name
  end
end
for _, m in ipairs(modals) do
  emit({ type = "modal", id = m.__modal_id, name = rawget(m, "__name"), line = m.line })
end
-- Also name hotkeys stored in globals (antinoteLeader, f19, ...).
local hk_names = {}
for name, v in pairs(env) do
  if is_hotkey[v] then
    hk_names[v] = name
  end
end

-- Flatten a RecursiveBinder tree into key paths under its hotkey.
local function rb_walk(hk, tree, seq)
  for k, v in pairs(tree) do
    if type(k) == "table" and k[2] ~= nil then
      local step = { mods = as_list(k[1]), key = tostring(k[2]) }
      local path = {}
      for i, s in ipairs(seq) do
        path[i] = s
      end
      path[#path + 1] = step
      local group = type(v) == "table" and getmetatable(v) == nil
      emit({
        type = "hotkey",
        mods = hk.mods,
        key = hk.key,
        line = hk.line,
        seq = path,
        label = k[3] and tostring(k[3]) or nil,
        group = group or nil,
        enabled = hk.enabled,
        pressed = (not group) and run_callback(v) or nil,
      })
      if group then
        rb_walk(hk, v, path)
      end
    end
  end
end

for _, hk in ipairs(hotkeys) do
  if rb_trees[hk.pressed] then
    rb_walk(hk, rb_trees[hk.pressed], {})
    hk.label = hk.label or "RecursiveBinder menu"
    hk.group = true
    hk.pressed = nil
  end
end

for _, hk in ipairs(hotkeys) do
  emit({
    label = hk.label,
    group = hk.group,
    type = "hotkey",
    mods = hk.mods,
    key = hk.key,
    line = hk.line,
    modal = hk.modal,
    entry_for = hk.entry_for,
    enabled = hk.enabled,
    message = hk.message,
    name = hk_names[hk],
    pressed = run_callback(hk.pressed),
    released = run_callback(hk.released),
  })
end
