"""Decoders for the binary and numeric shortcut encodings macOS apps use."""

from __future__ import annotations

import plistlib
from typing import Any

from . import chords

# HIToolbox kVK_* virtual key codes (ANSI layout), as base keys.
KEYCODES: dict[int, str] = {
    0: "a", 1: "s", 2: "d", 3: "f", 4: "h", 5: "g", 6: "z", 7: "x", 8: "c", 9: "v",
    11: "b", 12: "q", 13: "w", 14: "e", 15: "r", 16: "y", 17: "t", 18: "1", 19: "2",
    20: "3", 21: "4", 22: "6", 23: "5", 24: "=", 25: "9", 26: "7", 27: "-", 28: "8",
    29: "0", 30: "]", 31: "o", 32: "u", 33: "[", 34: "i", 35: "p", 36: "return",
    37: "l", 38: "j", 39: "'", 40: "k", 41: ";", 42: "\\", 43: ",", 44: "/", 45: "n",
    46: "m", 47: ".", 48: "tab", 49: "space", 50: "`", 51: "delete", 53: "escape",
    64: "f17", 65: "keypad.", 67: "keypad*", 69: "keypad+", 71: "keypadclear",
    75: "keypad/", 76: "keypadenter", 78: "keypad-", 79: "f18", 80: "f19",
    81: "keypad=", 82: "keypad0", 83: "keypad1", 84: "keypad2", 85: "keypad3",
    86: "keypad4", 87: "keypad5", 88: "keypad6", 89: "keypad7", 90: "f20",
    91: "keypad8", 92: "keypad9", 96: "f5", 97: "f6", 98: "f7", 99: "f3", 100: "f8",
    101: "f9", 103: "f11", 105: "f13", 106: "f16", 107: "f14", 109: "f10",
    111: "f12", 113: "f15", 114: "help", 115: "home", 116: "pageup",
    117: "forwarddelete", 118: "f4", 119: "end", 120: "f2", 121: "pagedown",
    122: "f1", 123: "left", 124: "right", 125: "down", 126: "up",
}  # fmt: skip

# NSEvent.ModifierFlags (MASShortcut ModifierFlags, symbolic hotkey masks).
NSEVENT_MODS = {
    0x20000: "shift",
    0x40000: "ctrl",
    0x80000: "alt",
    0x100000: "cmd",
    0x800000: "fn",
}


# Carbon modifier bits (RegisterEventHotKey; Tuna, CleanShot, KeyboardShortcuts).
CARBON_MODS = {
    256: "cmd",
    512: "shift",
    2048: "alt",
    4096: "ctrl",
}

# Keys macOS always reports with the fn flag set; the flag isn't a real modifier there.
_FN_KEYS = {"left", "right", "up", "down", "home", "end", "pageup", "pagedown", "forwarddelete", "help"}


# Modifier keys pressed on their own (Superwhisper's push-to-talk on right ⌘).
MODIFIER_KEYS = {
    54: "right_cmd", 55: "left_cmd", 56: "left_shift", 57: "capslock", 58: "left_alt",
    59: "left_ctrl", 60: "right_shift", 61: "right_alt", 62: "right_ctrl", 63: "fn",
}  # fmt: skip


def key_name(code: int) -> str:
    return KEYCODES.get(code) or MODIFIER_KEYS.get(code) or f"keycode{code}"


def _chord(mods: list[str], key: str) -> str:
    if key in MODIFIER_KEYS.values():
        return key  # the key is the modifier the flags report
    if key in _FN_KEYS or (key.startswith("f") and key[1:].isdigit()):
        mods = [m for m in mods if m != "fn"]
    return chords.chord(mods, key)


def nsevent_chord(keycode: int, flags: int) -> str:
    return _chord([name for bit, name in NSEVENT_MODS.items() if flags & bit], key_name(keycode))


def carbon_chord(keycode: int, mods: int) -> str:
    return _chord([name for bit, name in CARBON_MODS.items() if mods & bit], key_name(keycode))


def keyed_archive(data: bytes) -> Any:
    """Resolve an NSKeyedArchiver plist into plain Python values.

    Objects become dicts (with ``$class`` replaced by the class name),
    ``NS.objects`` arrays become lists, UIDs are followed.
    """
    plist = plistlib.loads(data)
    objects = plist["$objects"]

    def resolve(v: Any, depth: int = 0) -> Any:
        if depth > 50:
            raise ValueError("archive nests too deep")
        if isinstance(v, plistlib.UID):
            v = objects[v.data]
        if v == "$null":
            return None
        if isinstance(v, dict):
            if "NS.objects" in v:
                return [resolve(x, depth + 1) for x in v["NS.objects"]]
            out = {}
            for k, x in v.items():
                if k == "$class":
                    out["$class"] = objects[x.data]["$classname"]
                else:
                    out[k] = resolve(x, depth + 1)
            return out
        return v

    return resolve(plist["$top"]["root"])


def mas_shortcut(obj: dict[str, Any] | None) -> str | None:
    """Chord from a decoded MASShortcut (or subclass) object."""
    if not obj or "KeyCode" not in obj:
        return None
    return nsevent_chord(int(obj["KeyCode"]), int(obj.get("ModifierFlags", 0)))
