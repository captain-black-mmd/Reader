from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import re
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any, Callable, Literal, Optional

NotePosition = Literal["bottom", "top"]


# --- Win32 RichEdit50W (msftedit.dll) constants & 4-byte packed structs ---

_WM_USER = 0x0400
_WM_GETTEXT = 0x000D
_WM_GETTEXTLENGTH = 0x000E
_WM_SETTEXT = 0x000C

_EM_GETMODIFY = 0x00B8
_EM_SETMODIFY = 0x00B9
_EM_SETRECT = 0x00B3
_EM_REPLACESEL = 0x00C2
_EM_EMPTYUNDOBUFFER = 0x00CD
_EM_EXGETSEL = _WM_USER + 52
_EM_EXSETSEL = _WM_USER + 55
_EM_GETCHARFORMAT = _WM_USER + 58
_EM_GETPARAFORMAT = _WM_USER + 61
_EM_SETBKGNDCOLOR = _WM_USER + 67
_EM_SETCHARFORMAT = _WM_USER + 68
_EM_SETPARAFORMAT = _WM_USER + 71
_EM_STREAMIN = _WM_USER + 73
_EM_STREAMOUT = _WM_USER + 74
_EM_SETLANGOPTIONS = _WM_USER + 120

_IMF_DUALFONT = 0x0080

_SCF_DEFAULT = 0x0000
_SCF_SELECTION = 0x0001
_SCF_ALL = 0x0004

_CFM_BOLD = 0x00000001
_CFM_ITALIC = 0x00000002
_CFM_UNDERLINE = 0x00000004
_CFM_STRIKEOUT = 0x00000008
_CFM_BACKCOLOR = 0x04000000
_CFM_CHARSET = 0x08000000
_CFM_FACE = 0x20000000
_CFM_COLOR = 0x40000000
_CFM_SIZE = 0x80000000

_CFE_BOLD = 0x00000001
_CFE_ITALIC = 0x00000002
_CFE_UNDERLINE = 0x00000004
_CFE_STRIKEOUT = 0x00000008
_CFE_AUTOBACKCOLOR = 0x04000000

_PFM_STARTINDENT = 0x00000001
_PFM_OFFSET = 0x00000004
_PFM_ALIGNMENT = 0x00000008
_PFM_NUMBERING = 0x00000020
_PFM_LINESPACING = 0x00000100
_PFM_NUMBERINGSTYLE = 0x00002000
_PFM_NUMBERINGTAB = 0x00004000
_PFM_NUMBERINGSTART = 0x00008000
_PFM_RTLPARA = 0x00010000

_PFE_RTLPARA = 0x0001
_PFA_LEFT = 1
_PFA_RIGHT = 2
_PFN_NONE = 0
_PFN_BULLET = 1
_PFN_ARABIC = 2
_PFNS_PERIOD = 0x0200

_SF_RTF = 0x0002

_WS_CHILD = 0x40000000
_WS_VISIBLE = 0x10000000
_WS_VSCROLL = 0x00200000
_ES_RIGHT = 0x0002
_ES_MULTILINE = 0x0004
_ES_AUTOVSCROLL = 0x0040
_ES_NOHIDESEL = 0x0100
_ES_WANTRETURN = 0x1000

_WS_EX_RIGHT = 0x00001000
_WS_EX_RTLREADING = 0x00002000
_WS_EX_LEFTSCROLLBAR = 0x00004000
_SW_HIDE = 0
_SW_SHOW = 5

if sys.platform == "win32":
    _EDITSTREAMCALLBACK = ctypes.WINFUNCTYPE(
        wintypes.DWORD,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_ubyte),
        wintypes.LONG,
        ctypes.POINTER(wintypes.LONG),
    )

    class _CHARFORMAT2W(ctypes.Structure):
        _pack_ = 4
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("dwMask", wintypes.DWORD),
            ("dwEffects", wintypes.DWORD),
            ("yHeight", wintypes.LONG),
            ("yOffset", wintypes.LONG),
            ("crTextColor", wintypes.DWORD),
            ("bCharSet", ctypes.c_ubyte),
            ("bPitchAndFamily", ctypes.c_ubyte),
            ("szFaceName", ctypes.c_wchar * 32),
            ("_wPad2", wintypes.WORD),
            ("wWeight", wintypes.WORD),
            ("sSpacing", ctypes.c_short),
            ("crBackColor", wintypes.DWORD),
            ("lcid", wintypes.DWORD),
            ("dwReserved", wintypes.DWORD),
            ("sStyle", ctypes.c_short),
            ("wKerning", wintypes.WORD),
            ("bUnderlineType", ctypes.c_ubyte),
            ("bAnimation", ctypes.c_ubyte),
            ("bRevAuthor", ctypes.c_ubyte),
            ("bUnderlineColor", ctypes.c_ubyte),
        ]

    class _PARAFORMAT2(ctypes.Structure):
        _pack_ = 4
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("dwMask", wintypes.DWORD),
            ("wNumbering", wintypes.WORD),
            ("wEffects", wintypes.WORD),
            ("dxStartIndent", wintypes.LONG),
            ("dxRightIndent", wintypes.LONG),
            ("dxOffset", wintypes.LONG),
            ("wAlignment", wintypes.WORD),
            ("cTabCount", ctypes.c_short),
            ("rgxTabs", wintypes.LONG * 32),
            ("dySpaceBefore", wintypes.LONG),
            ("dySpaceAfter", wintypes.LONG),
            ("dyLineSpacing", wintypes.LONG),
            ("sStyle", ctypes.c_short),
            ("bLineSpacingRule", ctypes.c_ubyte),
            ("bOutlineLevel", ctypes.c_ubyte),
            ("wShadingWeight", wintypes.WORD),
            ("wShadingStyle", wintypes.WORD),
            ("wNumberingStart", wintypes.WORD),
            ("wNumberingStyle", wintypes.WORD),
            ("wNumberingTab", wintypes.WORD),
            ("wBorderSpace", wintypes.WORD),
            ("wBorderWidth", wintypes.WORD),
            ("wBorders", wintypes.WORD),
        ]

    class _CHARRANGE(ctypes.Structure):
        _pack_ = 4
        _fields_ = [
            ("cpMin", wintypes.LONG),
            ("cpMax", wintypes.LONG),
        ]

    class _EDITSTREAM(ctypes.Structure):
        _pack_ = 4
        _fields_ = [
            ("dwCookie", ctypes.c_size_t),
            ("dwError", wintypes.DWORD),
            ("pfnCallback", _EDITSTREAMCALLBACK),
        ]

    _kernel32 = ctypes.windll.kernel32
    _user32 = ctypes.windll.user32

    _kernel32.LoadLibraryW.argtypes = [wintypes.LPCWSTR]
    _kernel32.LoadLibraryW.restype = wintypes.HMODULE
    _kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE

    _user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    _user32.CreateWindowExW.restype = wintypes.HWND
    _user32.DestroyWindow.argtypes = [wintypes.HWND]
    _user32.DestroyWindow.restype = wintypes.BOOL
    _user32.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
    _user32.MoveWindow.restype = wintypes.BOOL
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL
    _user32.SetFocus.argtypes = [wintypes.HWND]
    _user32.SetFocus.restype = wintypes.HWND
    _user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetClientRect.restype = wintypes.BOOL
    _user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.SendMessageW.restype = ctypes.c_ssize_t

    _MSFTEDIT_HANDLE = _kernel32.LoadLibraryW("msftedit.dll")
else:
    _MSFTEDIT_HANDLE = None


def _hex_to_colorref(hex_str: str) -> int:
    h = hex_str.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


def _hex_to_rtf_color_entry(hex_str: str) -> str:
    h = hex_str.lstrip("#")
    return f"\\red{int(h[0:2], 16)}\\green{int(h[2:4], 16)}\\blue{int(h[4:6], 16)};"


# All known UI theme default text colors so plain text stays crisp when switching light <-> dark themes
_KNOWN_THEME_TEXT_HEXES: tuple[str, ...] = (
    "#23211E",
    "#2B241E",
    "#1E2B22",
    "#D8DEE9",
    "#DDD3C6",
    "#CEDBD2",
    "#0F172A",
    "#E6EDF3",
    "#EAE0D5",
)


class _LocalEvent:
    """Minimal observer event matching ui_viewer.Event without circular imports."""

    def __init__(self) -> None:
        self._handlers: list[Callable[..., None]] = []

    def connect(self, handler: Callable[..., None]) -> None:
        if handler not in self._handlers:
            self._handlers.append(handler)

    def emit(self, *args: Any, **kwargs: Any) -> None:
        for handler in list(self._handlers):
            handler(*args, **kwargs)


class _NoteTooltip:
    """Compact dark hover tooltip showing title, shortcut badge, and short description."""

    DELAY_MS = 380

    def __init__(
        self,
        widget: tk.Widget,
        title: str,
        description: str,
        shortcut: Optional[str] = None,
    ) -> None:
        self._widget = widget
        self._title = title
        self._description = description
        self._shortcut = shortcut
        self._after_id: Optional[str] = None
        self._tip_win: Optional[tk.Toplevel] = None

        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._cancel, add="+")
        widget.bind("<ButtonPress>", self._cancel, add="+")
        widget.bind("<Destroy>", self._cancel, add="+")

    def _schedule(self, _e: tk.Event) -> None:
        self._cancel()
        self._after_id = self._widget.after(self.DELAY_MS, self._show)

    def _cancel(self, _e: Optional[tk.Event] = None) -> None:
        if self._after_id is not None:
            try:
                self._widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except tk.TclError:
                pass
            self._tip_win = None

    def _show(self) -> None:
        self._after_id = None
        if not self._widget.winfo_exists():
            return

        tip = tk.Toplevel(self._widget)
        tip.wm_overrideredirect(True)
        try:
            tip.wm_attributes("-topmost", True)
        except tk.TclError:
            pass

        frame = tk.Frame(tip, bg="#1C2129", highlightbackground="#333C4A", highlightthickness=1, padx=9, pady=6)
        frame.pack()

        hdr = tk.Frame(frame, bg="#1C2129")
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text=self._title, bg="#1C2129", fg="#ECEFF4", font=("Tahoma", 9, "bold")).pack(side=tk.RIGHT)
        if self._shortcut:
            tk.Label(hdr, text=f"[{self._shortcut}]", bg="#1C2129", fg="#93B8E6", font=("Consolas", 9, "bold")).pack(
                side=tk.RIGHT, padx=(0, 7)
            )
        tk.Label(
            frame,
            text=self._description,
            bg="#1C2129",
            fg="#BAC4D4",
            font=("Tahoma", 8),
            justify=tk.RIGHT,
            wraplength=230,
        ).pack(anchor=tk.E, pady=(3, 0))

        tip.update_idletasks()
        tw, th = tip.winfo_reqwidth(), tip.winfo_reqheight()
        sw, sh = tip.winfo_screenwidth(), tip.winfo_screenheight()
        x = max(8, min(self._widget.winfo_rootx() + self._widget.winfo_width() // 2 - tw // 2, sw - tw - 8))
        y = self._widget.winfo_rooty() - th - 7
        if y < 8:
            y = min(sh - th - 10, self._widget.winfo_rooty() + self._widget.winfo_height() + 7)
        tip.wm_geometry(f"+{x}+{y}")
        self._tip_win = tip


class _FlatButton(tk.Label):
    """Flat themed button for the note header and formatting ribbon."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        variant: Literal["ghost", "secondary", "primary"] = "secondary",
        font: Any = ("Tahoma", 9),
        padx: int = 8,
        pady: int = 3,
    ) -> None:
        super().__init__(
            parent,
            text=text,
            font=font,
            cursor="hand2",
            padx=padx,
            pady=pady,
            relief=tk.FLAT,
            highlightthickness=1,
        )
        self._command = command
        self._variant = variant
        self._active = False
        self._hovered = False
        self._palette: dict[str, str] = {}
        self._page_quotes: dict[str, str] = {}

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def set_text(self, text: str) -> None:
        self.configure(text=text)

    def set_active(self, active: bool) -> None:
        self._active = active
        self._refresh()

    def apply_palette(self, p: dict[str, str]) -> None:
        self._palette = p
        self._refresh()

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self._refresh()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._refresh()

    def _on_click(self, _e: tk.Event) -> None:
        self._command()

    def _refresh(self) -> None:
        p = self._palette
        if not p:
            return
        if self._variant == "primary":
            bg = p.get("accent_hover", "#254A70") if self._hovered else p.get("accent", "#2F5D8C")
            fg = p.get("accent_fg", "#FFFFFF")
            border = bg
        elif self._active:
            bg = p.get("checked_bg", "#E2EAF2")
            fg = p.get("accent", "#2F5D8C")
            border = p.get("accent", "#2F5D8C")
        elif self._variant == "ghost":
            bg = p.get("hover_bg", "#EDEAE3") if self._hovered else p.get("surface_alt", "#EFECE6")
            fg = p.get("text", "#23211E")
            border = p.get("border", "#E2DFD7") if self._hovered else p.get("surface_alt", "#EFECE6")
        else:
            bg = p.get("hover_bg", "#EDEAE3") if self._hovered else p.get("surface_alt", "#EFECE6")
            fg = p.get("text", "#23211E")
            border = p.get("accent", "#2F5D8C") if self._hovered else p.get("border", "#E2DFD7")

        self.configure(bg=bg, fg=fg, highlightbackground=border, highlightcolor=border)


class RichNoteCodec:
    """Encodes/decodes native RTF rich notes while staying compatible with plain text & V1 notes."""

    PREFIX_V1 = "<!--RICH_NOTE_V1-->"
    PREFIX_V2 = "<!--RICH_NOTE_V2-->"

    @classmethod
    def encode_v2(
        cls,
        plain_text: str,
        rtf: Optional[str],
        quotes: Optional[dict[str, str]] = None,
    ) -> str:
        if not plain_text.strip():
            return ""
        clean_quotes = {k: v for k, v in (quotes or {}).items() if k in plain_text}
        if not rtf and not clean_quotes:
            return plain_text
        payload: dict[str, Any] = {"v": 2, "text": plain_text, "rtf": rtf}
        if clean_quotes:
            payload["quotes"] = clean_quotes
        return cls.PREFIX_V2 + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def decode_with_quotes(cls, raw: str) -> tuple[str, Optional[str], dict[str, str]]:
        """Returns (plain_text, optional_rtf, quotes_map)."""
        if not raw:
            return ("", None, {})
        if raw.startswith(cls.PREFIX_V2):
            try:
                data = json.loads(raw[len(cls.PREFIX_V2) :])
                if isinstance(data, dict):
                    txt = str(data.get("text", ""))
                    rtf = data.get("rtf")
                    q = data.get("quotes")
                    q_map = {str(k): str(v) for k, v in q.items()} if isinstance(q, dict) else {}
                    return (txt, rtf if isinstance(rtf, str) else None, q_map)
            except (ValueError, TypeError):
                pass
        if raw.startswith(cls.PREFIX_V1):
            try:
                data = json.loads(raw[len(cls.PREFIX_V1) :])
                if isinstance(data, dict) and isinstance(data.get("text"), str):
                    return (data["text"], None, {})
            except (ValueError, TypeError):
                pass
        return (raw, None, {})

    @classmethod
    def decode(cls, raw: str) -> tuple[str, Optional[str]]:
        txt, rtf, _ = cls.decode_with_quotes(raw)
        return (txt, rtf)

    @classmethod
    def to_plain_text(cls, raw: str) -> str:
        return cls.decode(raw)[0]


class _ColorSwatchPopup(tk.Toplevel):
    """Floating color swatch grid that preserves native RichEdit selection."""

    def __init__(
        self,
        anchor_widget: tk.Widget,
        title: str,
        colors: list[tuple[str, str]],
        reset_label: str,
        palette: dict[str, str],
        on_pick: Callable[[Optional[str]], None],
    ) -> None:
        super().__init__(anchor_widget)
        self.wm_overrideredirect(True)
        try:
            self.wm_attributes("-topmost", True)
        except tk.TclError:
            pass

        self._on_pick = on_pick
        bg = palette.get("surface", "#FFFFFF")
        border = palette.get("border", "#CBD5E1")
        fg = palette.get("text", "#0F172A")

        frame = tk.Frame(self, bg=bg, highlightbackground=border, highlightthickness=1, padx=9, pady=8)
        frame.pack()

        tk.Label(
            frame,
            text=title,
            bg=bg,
            fg=palette.get("muted", fg),
            font=("Tahoma", 8, "bold"),
            anchor=tk.E,
        ).pack(fill=tk.X, pady=(0, 6))

        grid = tk.Frame(frame, bg=bg)
        grid.pack()
        cols = 4
        for idx, (label, hex_col) in enumerate(colors):
            r, c = divmod(idx, cols)
            swatch = tk.Label(
                grid,
                bg=hex_col,
                width=4,
                height=1,
                cursor="hand2",
                relief=tk.FLAT,
                highlightthickness=1,
                highlightbackground=border,
            )
            swatch.grid(row=r, column=c, padx=4, pady=4)
            swatch.bind("<Button-1>", lambda _e, col=hex_col: self._choose(col))
            _NoteTooltip(swatch, label, hex_col)

        reset_btn = _FlatButton(frame, text=reset_label, command=lambda: self._choose(None), variant="secondary", padx=8, pady=4)
        reset_btn.apply_palette(palette)
        reset_btn.pack(fill=tk.X, pady=(6, 0))

        self.update_idletasks()
        pw, ph = self.winfo_reqwidth(), self.winfo_reqheight()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = max(8, min(anchor_widget.winfo_rootx(), sw - pw - 8))
        y = anchor_widget.winfo_rooty() - ph - 5
        if y < 8:
            y = min(sh - ph - 8, anchor_widget.winfo_rooty() + anchor_widget.winfo_height() + 5)
        self.wm_geometry(f"+{x}+{y}")

        self.bind("<FocusOut>", lambda _e: self.destroy())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.focus_set()

    def _choose(self, color: Optional[str]) -> None:
        self.destroy()
        self._on_pick(color)


class _WinRichEdit(tk.Frame):
    """Embeds Windows native RICHEDIT50W (WordPad engine) for flawless Persian BiDi, RTL & Word-grade formatting."""

    POLL_INTERVAL_MS = 80

    def __init__(
        self,
        parent: tk.Widget,
        default_font: str,
        default_size: int,
        on_modified: Callable[[], None],
    ) -> None:
        super().__init__(parent, highlightthickness=1, bd=0)
        self._hwnd: Optional[int] = None
        self._on_modified = on_modified
        self._poll_after_id: Optional[str] = None
        self._suppress_modify: bool = False

        self._default_font = default_font
        self._default_size = default_size
        self._bg_hex = "#FFFFFF"
        self._fg_hex = "#23211E"
        self._pending_content: Optional[tuple[str, Optional[str]]] = None
        self._empty_wbuf = ctypes.create_unicode_buffer("")
        self._pending_style: Optional[dict[str, Any]] = None

        self.bind("<Configure>", self._on_configure)
        self.bind("<" "Map>", self._on_map)
        self.bind("<Unmap>", self._on_unmap)
        self.bind("<Destroy>", self._on_destroy)

    @property
    def is_ready(self) -> bool:
        return bool(self._hwnd)

    def _ensure_hwnd(self) -> bool:
        if self._hwnd:
            return True
        if not _MSFTEDIT_HANDLE:
            return False

        parent_hwnd = self.winfo_id()
        if not parent_hwnd:
            return False

        w = max(20, self.winfo_width())
        h = max(20, self.winfo_height())
        style = (
            _WS_CHILD
            | _WS_VISIBLE
            | _WS_VSCROLL
            | _ES_MULTILINE
            | _ES_AUTOVSCROLL
            | _ES_NOHIDESEL
            | _ES_WANTRETURN
        )
        ex_style = _WS_EX_LEFTSCROLLBAR
        hinst = _kernel32.GetModuleHandleW(None)

        hwnd = _user32.CreateWindowExW(
            ex_style,
            "RICHEDIT50W",
            "",
            style,
            0,
            0,
            w,
            h,
            parent_hwnd,
            None,
            hinst,
            None,
        )
        if not hwnd:
            return False

        self._hwnd = hwnd
        # Keep font size & Persian font locked (disable auto font-size shrink)
        _user32.SendMessageW(hwnd, _EM_SETLANGOPTIONS, 0, _IMF_DUALFONT)

        self._apply_bg_color(self._bg_hex)
        self._apply_default_char_format(self._default_font, self._default_size, self._fg_hex)
        self._apply_rtl_paragraph(numbering=None)
        self._update_inner_padding()

        if self._pending_content is not None:
            txt, rtf = self._pending_content
            p_style = self._pending_style
            self._pending_content = None
            self._pending_style = None
            self.load_content(txt, rtf, active_style=p_style)

        self._start_polling()
        return True

    def _update_inner_padding(self) -> None:
        if not self._hwnd:
            return
        rc = wintypes.RECT()
        if _user32.GetClientRect(self._hwnd, ctypes.byref(rc)):
            rc.left = min(rc.right, rc.left + 12)
            rc.right = max(rc.left + 10, rc.right - 12)
            rc.top = min(rc.bottom, rc.top + 8)
            rc.bottom = max(rc.top + 10, rc.bottom - 8)
            _user32.SendMessageW(self._hwnd, _EM_SETRECT, 0, ctypes.addressof(rc))

    def _on_map(self, _e: tk.Event) -> None:
        if self._ensure_hwnd() and self._hwnd:
            _user32.ShowWindow(self._hwnd, _SW_SHOW)

    def _on_unmap(self, _e: tk.Event) -> None:
        if self._hwnd:
            _user32.ShowWindow(self._hwnd, _SW_HIDE)

    def _on_configure(self, event: tk.Event) -> None:
        if not self._ensure_hwnd() or not self._hwnd:
            return
        w = max(10, event.width - 2)
        h = max(10, event.height - 2)
        _user32.MoveWindow(self._hwnd, 0, 0, w, h, True)
        self._update_inner_padding()

    def _on_destroy(self, _e: tk.Event) -> None:
        if self._poll_after_id is not None:
            try:
                self.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None
        if self._hwnd:
            _user32.DestroyWindow(self._hwnd)
            self._hwnd = None

    def _start_polling(self) -> None:
        if self._poll_after_id is None:
            self._poll_after_id = self.after(self.POLL_INTERVAL_MS, self._poll_modify)

    def _poll_modify(self) -> None:
        self._poll_after_id = None
        if not self._hwnd:
            return
        if not self._suppress_modify:
            modified = _user32.SendMessageW(self._hwnd, _EM_GETMODIFY, 0, 0)
            if modified:
                _user32.SendMessageW(self._hwnd, _EM_SETMODIFY, 0, 0)
                self._auto_adjust_paragraph_direction()
                self._on_modified()
        self._poll_after_id = self.after(self.POLL_INTERVAL_MS, self._poll_modify)

    def focus_editor(self) -> None:
        if self._hwnd:
            _user32.SetFocus(self._hwnd)

    def _apply_bg_color(self, hex_color: str) -> None:
        if self._hwnd:
            _user32.SendMessageW(self._hwnd, _EM_SETBKGNDCOLOR, 0, _hex_to_colorref(hex_color))

    def _apply_default_char_format(self, family: str, size_pt: int, fg_hex: str) -> None:
        if not self._hwnd:
            return
        cf = _CHARFORMAT2W()
        cf.cbSize = ctypes.sizeof(_CHARFORMAT2W)
        cf.dwMask = _CFM_FACE | _CFM_SIZE | _CFM_COLOR | _CFM_CHARSET
        cf.dwEffects = 0
        cf.yHeight = int(size_pt * 20)
        cf.crTextColor = _hex_to_colorref(fg_hex)
        cf.bCharSet = 1  # DEFAULT_CHARSET (full Persian + English)
        cf.szFaceName = family[:31]
        _user32.SendMessageW(self._hwnd, _EM_SETCHARFORMAT, _SCF_DEFAULT, ctypes.addressof(cf))

    def _apply_rtl_paragraph(self, numbering: Optional[int] = None, rtl: bool = True) -> None:
        if not self._hwnd:
            return
        pf = _PARAFORMAT2()
        pf.cbSize = ctypes.sizeof(_PARAFORMAT2)
        pf.dwMask = _PFM_RTLPARA | _PFM_ALIGNMENT | _PFM_LINESPACING
        pf.wEffects = _PFE_RTLPARA if rtl else 0
        pf.wAlignment = _PFA_RIGHT if rtl else _PFA_LEFT
        pf.bLineSpacingRule = 5  # Multiple of 20 (24 = 1.2x comfortable Persian line spacing)
        pf.dyLineSpacing = 24

        if numbering is not None:
            pf.dwMask |= (
                _PFM_NUMBERING
                | _PFM_NUMBERINGSTART
                | _PFM_NUMBERINGSTYLE
                | _PFM_NUMBERINGTAB
                | _PFM_STARTINDENT
                | _PFM_OFFSET
            )
            pf.wNumbering = numbering
            pf.wNumberingStart = 1
            pf.wNumberingStyle = _PFNS_PERIOD
            if numbering == _PFN_NONE:
                pf.dxStartIndent = 0
                pf.dxOffset = 0
                pf.wNumberingTab = 0
            else:
                pf.dxStartIndent = 340
                pf.dxOffset = 260
                pf.wNumberingTab = 260

        _user32.SendMessageW(self._hwnd, _EM_SETPARAFORMAT, 0, ctypes.addressof(pf))

    # --- Selection & Formatting Operations ---

    def has_selection(self) -> bool:
        if not self._hwnd:
            return False
        cr = _CHARRANGE()
        _user32.SendMessageW(self._hwnd, _EM_EXGETSEL, 0, ctypes.addressof(cr))
        return cr.cpMax > cr.cpMin

    def get_selection_charformat(self) -> _CHARFORMAT2W:
        cf = _CHARFORMAT2W()
        cf.cbSize = ctypes.sizeof(_CHARFORMAT2W)
        if self._hwnd:
            _user32.SendMessageW(self._hwnd, _EM_GETCHARFORMAT, _SCF_SELECTION, ctypes.addressof(cf))
        return cf

    def get_selection_numbering(self) -> int:
        if not self._hwnd:
            return _PFN_NONE
        pf = _PARAFORMAT2()
        pf.cbSize = ctypes.sizeof(_PARAFORMAT2)
        _user32.SendMessageW(self._hwnd, _EM_GETPARAFORMAT, 0, ctypes.addressof(pf))
        return int(pf.wNumbering)

    def apply_char_format(
        self,
        *,
        family: Optional[str] = None,
        size_pt: Optional[int] = None,
        bold: Optional[bool] = None,
        italic: Optional[bool] = None,
        underline: Optional[bool] = None,
        strike: Optional[bool] = None,
        fg_hex: Optional[str] = None,
        reset_fg: bool = False,
        bg_hex: Optional[str] = None,
        reset_bg: bool = False,
        update_default: bool = False,
        apply_all: bool = False,
    ) -> None:
        if not self._hwnd:
            return
        cf = _CHARFORMAT2W()
        cf.cbSize = ctypes.sizeof(_CHARFORMAT2W)
        mask = 0
        effects = 0

        if family is not None:
            mask |= _CFM_FACE | _CFM_CHARSET
            cf.bCharSet = 1
            cf.szFaceName = family[:31]
        if size_pt is not None:
            mask |= _CFM_SIZE
            cf.yHeight = int(size_pt * 20)
        if bold is not None:
            mask |= _CFM_BOLD
            if bold:
                effects |= _CFE_BOLD
        if italic is not None:
            mask |= _CFM_ITALIC
            if italic:
                effects |= _CFE_ITALIC
        if underline is not None:
            mask |= _CFM_UNDERLINE
            if underline:
                effects |= _CFE_UNDERLINE
        if strike is not None:
            mask |= _CFM_STRIKEOUT
            if strike:
                effects |= _CFE_STRIKEOUT
        if reset_fg:
            mask |= _CFM_COLOR
            cf.crTextColor = _hex_to_colorref(self._fg_hex)
        elif fg_hex is not None:
            mask |= _CFM_COLOR
            cf.crTextColor = _hex_to_colorref(fg_hex)
        if reset_bg:
            mask |= _CFM_BACKCOLOR
            effects |= _CFE_AUTOBACKCOLOR
        elif bg_hex is not None:
            mask |= _CFM_BACKCOLOR
            cf.crBackColor = _hex_to_colorref(bg_hex)

        if mask == 0:
            return

        cf.dwMask = mask
        cf.dwEffects = effects
        scope = _SCF_ALL if apply_all else _SCF_SELECTION
        _user32.SendMessageW(self._hwnd, _EM_SETCHARFORMAT, scope, ctypes.addressof(cf))

        if update_default:
            self._apply_default_char_format(
                family or self._default_font,
                size_pt or self._default_size,
                self._fg_hex,
            )

    @staticmethod
    def _detect_line_rtl(line_text: str) -> bool:
        """Defaults empty/Persian lines to RTL (right) and English/Latin lines to LTR (left)."""
        for ch in line_text:
            code = ord(ch)
            if (
                (0x0600 <= code <= 0x06FF)
                or (0x0750 <= code <= 0x077F)
                or (0x08A0 <= code <= 0x08FF)
                or (0xFB50 <= code <= 0xFDFF)
                or (0xFE70 <= code <= 0xFEFF)
            ):
                return True
            if ("A" <= ch <= "Z") or ("a" <= ch <= "z"):
                return False
        return True

    def _get_current_paragraph_rtl(self) -> bool:
        if not self._hwnd:
            return True
        cr = _CHARRANGE()
        _user32.SendMessageW(self._hwnd, _EM_EXGETSEL, 0, ctypes.addressof(cr))
        plain = self.get_plain_text()
        pos = max(0, min(len(plain), int(cr.cpMin)))
        p_start = plain.rfind("\n", 0, pos) + 1
        p_end = plain.find("\n", pos)
        if p_end == -1:
            p_end = len(plain)
        return self._detect_line_rtl(plain[p_start:p_end])

    def _auto_adjust_paragraph_direction(self) -> None:
        if not self._hwnd:
            return
        want_rtl = self._get_current_paragraph_rtl()
        pf = _PARAFORMAT2()
        pf.cbSize = ctypes.sizeof(_PARAFORMAT2)
        _user32.SendMessageW(self._hwnd, _EM_GETPARAFORMAT, 0, ctypes.addressof(pf))
        is_rtl = bool(pf.wEffects & _PFE_RTLPARA) and (pf.wAlignment == _PFA_RIGHT)
        is_ltr = (not bool(pf.wEffects & _PFE_RTLPARA)) and (pf.wAlignment == _PFA_LEFT)
        if (want_rtl and not is_rtl) or ((not want_rtl) and not is_ltr):
            self._apply_rtl_paragraph(numbering=None, rtl=want_rtl)
            _user32.SendMessageW(self._hwnd, _EM_SETMODIFY, 0, 0)

    def set_list_mode(self, numbering: int) -> None:
        if not self._hwnd:
            return
        self._apply_rtl_paragraph(numbering=numbering, rtl=self._get_current_paragraph_rtl())

    def clear_formatting(self, family: str, size_pt: int) -> None:
        if not self._hwnd:
            return
        apply_all = not self.has_selection()
        self.apply_char_format(
            family=family,
            size_pt=size_pt,
            bold=False,
            italic=False,
            underline=False,
            strike=False,
            reset_fg=True,
            reset_bg=True,
            apply_all=apply_all,
        )
        if not apply_all:
            self._apply_rtl_paragraph(numbering=_PFN_NONE)

    # --- Content Serialization (RTF + Plain Text) ---

    def get_plain_text(self) -> str:
        if not self._hwnd:
            return self._pending_content[0] if self._pending_content else ""
        length = _user32.SendMessageW(self._hwnd, _WM_GETTEXTLENGTH, 0, 0)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 2)
        _user32.SendMessageW(self._hwnd, _WM_GETTEXT, length + 1, ctypes.addressof(buf))
        return buf.value.replace("\r\n", "\n").replace("\r", "\n")

    def get_rtf(self) -> Optional[str]:
        if not self._hwnd:
            return self._pending_content[1] if self._pending_content else None
        chunks: list[bytes] = []

        def _cb(_cookie: int, pb_buff: Any, cb: int, pcb: Any) -> int:
            if cb > 0:
                chunks.append(ctypes.string_at(pb_buff, cb))
            pcb[0] = cb
            return 0

        callback = _EDITSTREAMCALLBACK(_cb)
        es = _EDITSTREAM(0, 0, callback)
        _user32.SendMessageW(self._hwnd, _EM_STREAMOUT, _SF_RTF, ctypes.addressof(es))
        if es.dwError != 0 or not chunks:
            return None
        return b"".join(chunks).decode("latin1", errors="ignore")

    def _stream_in_rtf(self, rtf_str: str) -> None:
        if not self._hwnd:
            return
        data = rtf_str.encode("latin1", errors="ignore")
        pos = 0
        total = len(data)

        def _cb(_cookie: int, pb_buff: Any, cb: int, pcb: Any) -> int:
            nonlocal pos
            remaining = total - pos
            if remaining <= 0 or cb <= 0:
                pcb[0] = 0
                return 0
            count = min(cb, remaining)
            ctypes.memmove(pb_buff, data[pos : pos + count], count)
            pos += count
            pcb[0] = count
            return 0

        callback = _EDITSTREAMCALLBACK(_cb)
        es = _EDITSTREAM(0, 0, callback)
        _user32.SendMessageW(self._hwnd, _EM_STREAMIN, _SF_RTF, ctypes.addressof(es))

    def _recolor_default_rtf_text(self, rtf_str: str, target_fg_hex: str) -> str:
        """Adapts previously saved theme-default text colors to the currently active theme."""
        target_entry = _hex_to_rtf_color_entry(target_fg_hex)

        def _replace_colortbl(match: re.Match[str]) -> str:
            tbl = match.group(0)
            for known_hex in _KNOWN_THEME_TEXT_HEXES:
                old_entry = _hex_to_rtf_color_entry(known_hex)
                if old_entry in tbl:
                    tbl = tbl.replace(old_entry, target_entry)
            return tbl

        return re.sub(r"\{\\colortbl\b[^}]*\}", _replace_colortbl, rtf_str, count=1)

    def load_content(self, plain_text: str, rtf: Optional[str], active_style: Optional[dict[str, Any]] = None) -> None:
        if not self._hwnd:
            self._pending_content = (plain_text, rtf)
            self._pending_style = dict(active_style) if active_style else None
            return

        self._suppress_modify = True
        try:
            # Clear current document first
            _user32.SendMessageW(self._hwnd, _WM_SETTEXT, 0, ctypes.addressof(self._empty_wbuf))
            fam = str(active_style["fam"]) if active_style else self._default_font
            sz = int(active_style["sz"]) if active_style else self._default_size
            self._default_font = fam
            self._default_size = sz
            self._apply_default_char_format(fam, sz, self._fg_hex)
            self._apply_rtl_paragraph(numbering=_PFN_NONE)

            if rtf:
                adapted_rtf = self._recolor_default_rtf_text(rtf, self._fg_hex)
                self._stream_in_rtf(adapted_rtf)
            elif plain_text:
                wbuf = ctypes.create_unicode_buffer(plain_text.replace("\n", "\r\n"))
                _user32.SendMessageW(self._hwnd, _WM_SETTEXT, 0, ctypes.addressof(wbuf))
                self.apply_char_format(family=fam, size_pt=sz, reset_fg=True, reset_bg=True, apply_all=True)
                self._apply_rtl_paragraph(numbering=_PFN_NONE)

            # Move caret to end and apply sticky active style for next typing
            end_cr = _CHARRANGE(-1, -1)
            _user32.SendMessageW(self._hwnd, _EM_EXSETSEL, 0, ctypes.addressof(end_cr))
            if active_style:
                self.apply_char_format(
                    family=str(active_style["fam"]),
                    size_pt=int(active_style["sz"]),
                    bold=bool(active_style["b"]),
                    italic=bool(active_style["i"]),
                    underline=bool(active_style["u"]),
                    strike=bool(active_style["st"]),
                    fg_hex=active_style.get("fg"),
                    reset_fg=(active_style.get("fg") is None),
                    bg_hex=active_style.get("bg"),
                    reset_bg=(active_style.get("bg") is None),
                )

            _user32.SendMessageW(self._hwnd, _EM_EMPTYUNDOBUFFER, 0, 0)
            _user32.SendMessageW(self._hwnd, _EM_SETMODIFY, 0, 0)
        finally:
            self._suppress_modify = False

    def append_text(
        self,
        text: str,
        active_style: Optional[dict[str, Any]] = None,
        trailing_newline: bool = False,
    ) -> None:
        """Appends text to the end of the note without erasing existing rich formatting."""
        clean = (text or "").strip()
        if not clean:
            return
        suffix = "\r\n" if trailing_newline else ""
        if not self._hwnd:
            self._ensure_hwnd()
        if not self._hwnd:
            prev_txt = self._pending_content[0] if self._pending_content else ""
            sep = "\n\n" if prev_txt.strip() else ""
            self._pending_content = (prev_txt + sep + clean + ("\n" if trailing_newline else ""), None)
            return

        existing = self.get_plain_text()
        prefix = "\r\n\r\n" if existing.strip() else ""
        insert_str = prefix + clean.replace("\r\n", "\n").replace("\n", "\r\n") + suffix

        end_cr = _CHARRANGE(-1, -1)
        _user32.SendMessageW(self._hwnd, _EM_EXSETSEL, 0, ctypes.addressof(end_cr))
        if active_style:
            self.apply_char_format(
                family=str(active_style["fam"]),
                size_pt=int(active_style["sz"]),
                bold=bool(active_style["b"]),
                italic=bool(active_style["i"]),
                underline=bool(active_style["u"]),
                strike=bool(active_style["st"]),
                fg_hex=active_style.get("fg"),
                reset_fg=(active_style.get("fg") is None),
                bg_hex=active_style.get("bg"),
                reset_bg=(active_style.get("bg") is None),
            )
        wbuf = ctypes.create_unicode_buffer(insert_str)
        _user32.SendMessageW(self._hwnd, _EM_REPLACESEL, 1, ctypes.addressof(wbuf))
        self._auto_adjust_paragraph_direction()
        self._on_modified()

    def append_styled_quote(
        self,
        snippet: str,
        quote_fg_hex: str,
        quote_bg_hex: Optional[str] = None,
        active_style: Optional[dict[str, Any]] = None,
    ) -> None:
        """Inserts a compact, theme-tinted quote bar and moves caret to a fresh normal line below."""
        clean = (snippet or "").strip()
        if not clean:
            return
        if not self._hwnd:
            self._ensure_hwnd()
        if not self._hwnd:
            prev_txt = self._pending_content[0] if self._pending_content else ""
            sep = "\n\n" if prev_txt.strip() else ""
            self._pending_content = (prev_txt + sep + clean + "\n", None)
            return

        existing = self.get_plain_text()
        prefix = "\r\n\r\n" if existing.strip() else ""

        end_cr = _CHARRANGE(-1, -1)
        _user32.SendMessageW(self._hwnd, _EM_EXSETSEL, 0, ctypes.addressof(end_cr))

        if prefix:
            pbuf = ctypes.create_unicode_buffer(prefix)
            _user32.SendMessageW(self._hwnd, _EM_REPLACESEL, 1, ctypes.addressof(pbuf))

        fam = str(active_style["fam"]) if active_style else self._default_font
        sz = max(10, (int(active_style["sz"]) if active_style else self._default_size) - 1)
        self.apply_char_format(
            family=fam,
            size_pt=sz,
            bold=False,
            italic=True,
            underline=False,
            strike=False,
            fg_hex=quote_fg_hex,
            bg_hex=quote_bg_hex,
            reset_bg=(quote_bg_hex is None),
        )
        qbuf = ctypes.create_unicode_buffer(f" {clean} ")
        _user32.SendMessageW(self._hwnd, _EM_REPLACESEL, 1, ctypes.addressof(qbuf))

        # Reset format & start a clean line below for user annotation
        if active_style:
            self.apply_char_format(
                family=str(active_style["fam"]),
                size_pt=int(active_style["sz"]),
                bold=bool(active_style["b"]),
                italic=bool(active_style["i"]),
                underline=bool(active_style["u"]),
                strike=bool(active_style["st"]),
                fg_hex=active_style.get("fg"),
                reset_fg=(active_style.get("fg") is None),
                bg_hex=active_style.get("bg"),
                reset_bg=(active_style.get("bg") is None),
            )
        else:
            self.apply_char_format(reset_fg=True, reset_bg=True, italic=False)

        nl_buf = ctypes.create_unicode_buffer("\r\n")
        _user32.SendMessageW(self._hwnd, _EM_REPLACESEL, 1, ctypes.addressof(nl_buf))
        self._auto_adjust_paragraph_direction()
        self._on_modified()

    def apply_palette(self, p: dict[str, str], active_style: dict[str, Any]) -> None:
        new_bg = p.get("input_bg", "#FFFFFF")
        new_fg = p.get("text", "#23211E")
        border = p.get("border", "#E2DFD7")
        accent = p.get("accent", "#2F5D8C")

        fg_changed = new_fg.lower() != self._fg_hex.lower()
        self._bg_hex = new_bg
        self._fg_hex = new_fg
        self.configure(bg=new_bg, highlightbackground=border, highlightcolor=accent)

        if not self._hwnd:
            return

        self._apply_bg_color(new_bg)
        self._apply_default_char_format(str(active_style["fam"]), int(active_style["sz"]), new_fg)

        if fg_changed and self.get_plain_text():
            cur_rtf = self.get_rtf()
            if cur_rtf:
                cr = _CHARRANGE()
                _user32.SendMessageW(self._hwnd, _EM_EXGETSEL, 0, ctypes.addressof(cr))
                self._suppress_modify = True
                try:
                    self._stream_in_rtf(self._recolor_default_rtf_text(cur_rtf, new_fg))
                    _user32.SendMessageW(self._hwnd, _EM_EXSETSEL, 0, ctypes.addressof(cr))
                    _user32.SendMessageW(self._hwnd, _EM_SETMODIFY, 0, 0)
                finally:
                    self._suppress_modify = False




class _SimpleCharFormat:
    def __init__(self, effects: int = 0) -> None:
        self.dwEffects = effects


class _CrossPlatformRichEdit(tk.Frame):
    """Cross-platform tk.Text fallback editor used on Linux/macOS (matches _WinRichEdit API)."""

    def __init__(
        self,
        parent: tk.Widget,
        default_font: str,
        default_size: int,
        on_modified: Callable[[], None],
    ) -> None:
        super().__init__(parent, highlightthickness=1, bd=0)
        self._on_modified = on_modified
        self._suppress_modify: bool = False
        self._default_font = default_font
        self._default_size = default_size
        self._bg_hex = "#FFFFFF"
        self._fg_hex = "#23211E"
        self._list_mode: int = _PFN_NONE
        self._tag_seq: int = 0
        self._custom_tags: set[str] = set()
        self._active_fmt: dict[str, Any] = {
            "fam": default_font,
            "sz": default_size,
            "b": False,
            "i": False,
            "u": False,
            "st": False,
            "fg": None,
            "bg": None,
        }

        self._scroll = ttk.Scrollbar(self, orient=tk.VERTICAL)
        self._text = tk.Text(
            self,
            wrap=tk.WORD,
            undo=True,
            bd=0,
            highlightthickness=0,
            padx=12,
            pady=8,
            spacing1=2,
            spacing3=3,
            font=(default_font, default_size),
            yscrollcommand=self._scroll.set,
        )
        self._scroll.configure(command=self._text.yview)
        self._scroll.pack(side=tk.LEFT, fill=tk.Y)
        self._text.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self._text.tag_configure("dir_rtl", justify=tk.RIGHT)
        self._text.tag_configure("dir_ltr", justify=tk.LEFT)

        self._text.bind("<<Modified>>", self._on_tk_modified)
        self._text.bind("<Return>", self._on_return_key)

    @property
    def is_ready(self) -> bool:
        return True

    def focus_editor(self) -> None:
        self._text.focus_set()

    def _apply_default_char_format(self, family: str, size_pt: int, fg_hex: str) -> None:
        self._default_font = family
        self._default_size = int(size_pt)
        self._fg_hex = fg_hex
        self._text.configure(font=(family, int(size_pt)), fg=fg_hex)

    def _sync_line_directions(self) -> None:
        lines = self.get_plain_text().split("\n")
        for idx, line in enumerate(lines, 1):
            start = f"{idx}.0"
            end = f"{idx}.end"
            self._text.tag_remove("dir_rtl", start, end)
            self._text.tag_remove("dir_ltr", start, end)
            tag = "dir_rtl" if _WinRichEdit._detect_line_rtl(line) else "dir_ltr"
            self._text.tag_add(tag, start, end)

    def _on_tk_modified(self, _e: tk.Event) -> None:
        if not self._text.edit_modified():
            return
        self._text.edit_modified(False)
        if self._suppress_modify:
            return
        self._sync_line_directions()
        self._on_modified()

    def _on_return_key(self, _e: tk.Event) -> Optional[str]:
        if self._list_mode == _PFN_NONE:
            return None
        cur_line = self._text.get("insert linestart", "insert lineend")
        if self._list_mode == _PFN_BULLET:
            if cur_line.strip() in ("•", ""):
                self._list_mode = _PFN_NONE
                return None
            self._text.insert(tk.INSERT, "\n• ")
            self._sync_line_directions()
            return "break"
        if self._list_mode == _PFN_ARABIC:
            m = re.match(r"^\s*(\d+)\.\s*", cur_line)
            next_num = (int(m.group(1)) + 1) if m else 1
            if m and not cur_line[m.end() :].strip():
                self._list_mode = _PFN_NONE
                return None
            self._text.insert(tk.INSERT, f"\n{next_num}. ")
            self._sync_line_directions()
            return "break"
        return None

    def has_selection(self) -> bool:
        return bool(self._text.tag_ranges("sel"))

    def get_selection_charformat(self) -> _SimpleCharFormat:
        effects = 0
        idx = "sel.first" if self.has_selection() else "insert"
        for tag in self._text.tag_names(idx):
            f_opt = self._text.tag_cget(tag, "font")
            if isinstance(f_opt, str):
                low = f_opt.lower()
                if "bold" in low:
                    effects |= _CFE_BOLD
                if "italic" in low:
                    effects |= _CFE_ITALIC
                if "underline" in low:
                    effects |= _CFE_UNDERLINE
                if "overstrike" in low:
                    effects |= _CFE_STRIKEOUT
        return _SimpleCharFormat(effects)

    def get_selection_numbering(self) -> int:
        return self._list_mode

    def _make_style_tag(self, fmt: dict[str, Any]) -> str:
        self._tag_seq += 1
        tag = f"fmt_{self._tag_seq}"
        self._custom_tags.add(tag)
        styles: list[str] = []
        if fmt.get("b"):
            styles.append("bold")
        if fmt.get("i"):
            styles.append("italic")
        if fmt.get("u"):
            styles.append("underline")
        if fmt.get("st"):
            styles.append("overstrike")
        font_tuple = (str(fmt.get("fam") or self._default_font), int(fmt.get("sz") or self._default_size), " ".join(styles))
        kw: dict[str, Any] = {"font": font_tuple}
        if fmt.get("fg"):
            kw["foreground"] = fmt["fg"]
        if fmt.get("bg"):
            kw["background"] = fmt["bg"]
        self._text.tag_configure(tag, **kw)
        return tag

    def apply_char_format(
        self,
        *,
        family: Optional[str] = None,
        size_pt: Optional[int] = None,
        bold: Optional[bool] = None,
        italic: Optional[bool] = None,
        underline: Optional[bool] = None,
        strike: Optional[bool] = None,
        fg_hex: Optional[str] = None,
        reset_fg: bool = False,
        bg_hex: Optional[str] = None,
        reset_bg: bool = False,
        update_default: bool = False,
        apply_all: bool = False,
    ) -> None:
        fmt = dict(self._active_fmt)
        if family is not None:
            fmt["fam"] = family
        if size_pt is not None:
            fmt["sz"] = int(size_pt)
        if bold is not None:
            fmt["b"] = bool(bold)
        if italic is not None:
            fmt["i"] = bool(italic)
        if underline is not None:
            fmt["u"] = bool(underline)
        if strike is not None:
            fmt["st"] = bool(strike)
        if reset_fg:
            fmt["fg"] = None
        elif fg_hex is not None:
            fmt["fg"] = fg_hex
        if reset_bg:
            fmt["bg"] = None
        elif bg_hex is not None:
            fmt["bg"] = bg_hex

        if apply_all:
            tag = self._make_style_tag(fmt)
            self._text.tag_add(tag, "1.0", "end-1c")
        elif self.has_selection():
            tag = self._make_style_tag(fmt)
            self._text.tag_add(tag, "sel.first", "sel.last")
        else:
            self._active_fmt = fmt

        if update_default:
            self._apply_default_char_format(
                family or self._default_font,
                int(size_pt or self._default_size),
                self._fg_hex,
            )

    def set_list_mode(self, numbering: int) -> None:
        self._list_mode = numbering
        if numbering == _PFN_BULLET:
            cur = self._text.get("insert linestart", "insert lineend")
            if not cur.lstrip().startswith("• "):
                self._text.insert("insert linestart", "• ")
        elif numbering == _PFN_ARABIC:
            cur = self._text.get("insert linestart", "insert lineend")
            if not re.match(r"^\s*\d+\.\s*", cur):
                self._text.insert("insert linestart", "1. ")
        self._sync_line_directions()

    def clear_formatting(self, family: str, size_pt: int) -> None:
        start, end = ("sel.first", "sel.last") if self.has_selection() else ("1.0", "end")
        for tag in list(self._custom_tags):
            self._text.tag_remove(tag, start, end)
        self._apply_default_char_format(family, size_pt, self._fg_hex)

    def get_plain_text(self) -> str:
        return self._text.get("1.0", "end-1c").replace("\r\n", "\n").replace("\r", "\n")

    def get_rtf(self) -> Optional[str]:
        return None

    def load_content(
        self,
        plain_text: str,
        rtf: Optional[str],
        active_style: Optional[dict[str, Any]] = None,
    ) -> None:
        self._suppress_modify = True
        try:
            self._text.delete("1.0", tk.END)
            for tag in list(self._custom_tags):
                self._text.tag_delete(tag)
            self._custom_tags.clear()
            if active_style:
                self._active_fmt.update(active_style)
                self._apply_default_char_format(
                    str(active_style["fam"]), int(active_style["sz"]), self._fg_hex
                )
            if plain_text:
                self._text.insert("1.0", plain_text)
            self._sync_line_directions()
            self._text.mark_set(tk.INSERT, tk.END)
            self._text.edit_reset()
            self._text.edit_modified(False)
        finally:
            self._suppress_modify = False

    def append_text(
        self,
        text: str,
        active_style: Optional[dict[str, Any]] = None,
        trailing_newline: bool = False,
    ) -> None:
        clean = (text or "").strip()
        if not clean:
            return
        existing = self.get_plain_text()
        prefix = "\n\n" if existing.strip() else ""
        suffix = "\n" if trailing_newline else ""
        self._text.insert(tk.END, prefix + clean + suffix)
        self._text.see(tk.END)
        self._sync_line_directions()
        self._on_modified()

    def append_styled_quote(
        self,
        snippet: str,
        quote_fg_hex: str,
        quote_bg_hex: Optional[str] = None,
        active_style: Optional[dict[str, Any]] = None,
    ) -> None:
        clean = (snippet or "").strip()
        if not clean:
            return
        existing = self.get_plain_text()
        if existing.strip():
            self._text.insert(tk.END, "\n\n")
        fam = str(active_style["fam"]) if active_style else self._default_font
        sz = max(10, (int(active_style["sz"]) if active_style else self._default_size) - 1)
        tag = self._make_style_tag(
            {"fam": fam, "sz": sz, "i": True, "fg": quote_fg_hex, "bg": quote_bg_hex}
        )
        self._text.insert(tk.END, f" {clean} ", (tag,))
        self._text.insert(tk.END, "\n")
        self._text.see(tk.END)
        self._sync_line_directions()
        self._on_modified()

    def apply_palette(self, p: dict[str, str], active_style: dict[str, Any]) -> None:
        new_bg = p.get("input_bg", "#FFFFFF")
        new_fg = p.get("text", "#23211E")
        border = p.get("border", "#E2DFD7")
        accent = p.get("accent", "#2F5D8C")
        self._bg_hex = new_bg
        self._fg_hex = new_fg
        self.configure(bg=new_bg, highlightbackground=border, highlightcolor=accent)
        self._text.configure(
            bg=new_bg,
            fg=new_fg,
            insertbackground=new_fg,
            selectbackground=p.get("select_bg", accent),
            selectforeground=p.get("select_fg", "#FFFFFF"),
        )
        self._apply_default_char_format(str(active_style["fam"]), int(active_style["sz"]), new_fg)


class NotePanel(tk.Frame):
    """Word-grade Persian RTL note editor with sticky formatting, bullet/numbered lists, and refined highlights."""

    AUTOSAVE_DELAY_MS = 800
    FONT_SIZES: tuple[str, ...] = ("11", "12", "13", "14", "15", "16", "18", "20", "22", "24", "28")

    # Persian book & academic fonts prioritized first (B Nazanin default when installed)
    PREFERRED_FONTS: tuple[str, ...] = (
        "B Nazanin",
        "Nazanin",
        "B Lotus",
        "B Zar",
        "B Mitra",
        "B Roya",
        "B Yekan",
        "Vazirmatn",
        "Vazir",
        "IRANSans",
        "Sahel",
        "Noto Naskh Arabic",
        "Noto Sans Arabic",
        "DejaVu Sans",
        "FreeSans",
        "Liberation Sans",
        "Segoe UI",
        "Tahoma",
        "Arial",
        "Times New Roman",
        "Calibri",
        "Consolas",
    )

    B_SERIES_DEFAULT_14: set[str] = {"B Nazanin", "Nazanin", "B Lotus", "B Zar", "B Mitra", "B Roya"}

    TEXT_COLORS_LIGHT: list[tuple[str, str]] = [
        ("قرمز شرابی", "#B91C1C"),
        ("آبی لاجوردی", "#1D4ED8"),
        ("سبز یشمی", "#15803D"),
        ("نارنجی آجری", "#C2410C"),
        ("بنفش تیره", "#6D28D9"),
        ("فیروزه‌ای تیره", "#0F766E"),
        ("قهوه‌ای تیره", "#78350F"),
        ("خاکستری سربی", "#475569"),
    ]

    TEXT_COLORS_DARK: list[tuple[str, str]] = [
        ("مرجانی نرم", "#F28B82"),
        ("آبی آسمانی", "#8AB4F8"),
        ("نعنایی روشن", "#81C995"),
        ("طلایی گرم", "#FDD663"),
        ("یاسی روشن", "#C58AF9"),
        ("فیروزه‌ای روشن", "#78D9EC"),
        ("هلویی روشن", "#FCAD70"),
        ("نقره‌ای روشن", "#CBD5E1"),
    ]

    HIGHLIGHT_COLORS_LIGHT: list[tuple[str, str]] = [
        ("طلایی ملایم", "#FCE588"),
        ("نعنایی لطیف", "#B7F0D0"),
        ("آبی آسمانی", "#BBDDFC"),
        ("هلویی گرم", "#FCD5B5"),
        ("گلبهی / صورتی", "#F8C8DC"),
        ("یاسی روشن", "#DDD0FA"),
        ("فیروزه‌ای محو", "#B2EBE8"),
        ("زیتونی روشن", "#D7E7B8"),
    ]

    HIGHLIGHT_COLORS_DARK: list[tuple[str, str]] = [
        ("کهربایی گرم", "#6B4F1D"),
        ("یشمی عمیق", "#1E4D3B"),
        ("لاجوردی آرام", "#1E3F66"),
        ("آلبالویی نرم", "#632B3E"),
        ("بنفش مخملی", "#442E66"),
        ("فیروزه‌ای تیره", "#1A4A52"),
        ("مسی تیره", "#663822"),
        ("زیتونی تیره", "#3E4D24"),
    ]

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent)
        self.note_saved = _LocalEvent()
        self.swap_position_requested = _LocalEvent()
        self.hide_requested = _LocalEvent()
        self.style_settings_changed = _LocalEvent()

        self._save_after_id: Optional[str] = None
        self._dirty: bool = False
        self._ribbon_visible: bool = False
        self._palette: dict[str, str] = {}

        self._available_fonts = self._detect_available_fonts()
        self._default_family = self._available_fonts[0]
        self._default_size = 14 if self._default_family in self.B_SERIES_DEFAULT_14 else 12

        # Sticky active formatting state (never overwritten when clicking/selecting other lines)
        self._active_style: dict[str, Any] = {
            "fam": self._default_family,
            "sz": self._default_size,
            "b": False,
            "i": False,
            "u": False,
            "st": False,
            "fg": None,
            "bg": None,
            "list": _PFN_NONE,
        }

        self._build_header()
        self._build_formatting_ribbon()
        self._build_editor()

    def _detect_available_fonts(self) -> list[str]:
        installed = set(tkfont.families(self))
        found = [f for f in self.PREFERRED_FONTS if f in installed]
        if not found:
            found = ["Tahoma", "Arial"]
        return found

    def _build_header(self) -> None:
        self._header = tk.Frame(self)
        self._header.pack(fill=tk.X, padx=12, pady=(8, 4))

        self._title_label = tk.Label(self._header, text="یادداشت و خلاصه این صفحه", font=("Tahoma", 9, "bold"))
        self._title_label.pack(side=tk.RIGHT)

        self._status_label = tk.Label(self._header, text="", font=("Tahoma", 8))
        self._status_label.pack(side=tk.RIGHT, padx=(0, 10))

        self._hide_btn = _FlatButton(self._header, text="مخفی", command=self.hide_requested.emit, variant="secondary", padx=8, pady=3)
        self._hide_btn.pack(side=tk.LEFT, padx=(0, 4))
        _NoteTooltip(self._hide_btn, "بستن کادر یادداشت", "مخفی یا ظاهر کردن کادر یادداشت برای فضای مطالعه بیشتر", "N")

        self._save_btn = _FlatButton(self._header, text="ذخیره", command=lambda: self.flush_save(force=True), variant="primary", font=("Tahoma", 9, "bold"), padx=10, pady=3)
        self._save_btn.pack(side=tk.LEFT, padx=4)
        _NoteTooltip(self._save_btn, "ذخیره فوری یادداشت", "ذخیره بلافاصله یادداشت صفحه فعلی در پایگاه‌داده", "Ctrl+S")

        self._swap_btn = _FlatButton(self._header, text="انتقال به بالا", command=self.swap_position_requested.emit, variant="secondary", padx=9, pady=3)
        self._swap_btn.pack(side=tk.LEFT, padx=4)
        _NoteTooltip(self._swap_btn, "جابه‌جایی کادر یادداشت", "انتقال کادر یادداشت به بالا یا پایین صفحه کتاب", "T")

        self._ribbon_toggle_btn = _FlatButton(
            self._header,
            text="Aa ادیتور",
            command=self.toggle_formatting_bar,
            variant="secondary",
            font=("Tahoma", 9, "bold"),
            padx=10,
            pady=3,
        )
        self._ribbon_toggle_btn.pack(side=tk.LEFT, padx=4)
        _NoteTooltip(
            self._ribbon_toggle_btn,
            "نوار ابزار ویرایشگر متن",
            "باز و بسته کردن ابزارهای فونت، بولد، زیرخط، هایلایت و لیست شبیه Word",
        )

    def _build_formatting_ribbon(self) -> None:
        self._ribbon = tk.Frame(self, highlightthickness=1, padx=8, pady=5)
        self._ribbon_seps: list[tk.Frame] = []

        def add_sep() -> None:
            sep = tk.Frame(self._ribbon, width=1, height=20)
            sep.pack(side=tk.RIGHT, padx=6, pady=2)
            self._ribbon_seps.append(sep)

        # Font family
        self._fam_var = tk.StringVar(value=self._default_family)
        self._fam_combo = ttk.Combobox(
            self._ribbon,
            textvariable=self._fam_var,
            values=self._available_fonts,
            state="readonly",
            width=13,
            justify=tk.RIGHT,
        )
        self._fam_combo.pack(side=tk.RIGHT, padx=(0, 4))
        self._fam_combo.bind("<<ComboboxSelected>>", self._on_font_family_picked)
        _NoteTooltip(self._fam_combo, "انتخاب فونت", "تغییر فونت متن انتخاب‌شده یا ثابت نگه داشتن فونت برای ادامه تایپ")

        # Font size + quick steppers
        self._sz_var = tk.StringVar(value=str(self._default_size))
        self._sz_combo = ttk.Combobox(
            self._ribbon,
            textvariable=self._sz_var,
            values=self.FONT_SIZES,
            state="readonly",
            width=4,
            justify=tk.CENTER,
        )
        self._sz_combo.pack(side=tk.RIGHT, padx=2)
        self._sz_combo.bind("<<ComboboxSelected>>", self._on_font_size_picked)
        _NoteTooltip(self._sz_combo, "اندازه فونت", "سایز انتخابی روی کل ادامه تایپ و خطوط جدید ثابت می‌ماند.")

        self._sz_up_btn = _FlatButton(self._ribbon, text="A+", command=lambda: self._step_font_size(1), variant="ghost", font=("Tahoma", 8, "bold"), padx=6, pady=3)
        self._sz_up_btn.pack(side=tk.RIGHT, padx=1)
        _NoteTooltip(self._sz_up_btn, "درشت‌تر کردن متن", "افزایش اندازه فونت یک پله")

        self._sz_dn_btn = _FlatButton(self._ribbon, text="A-", command=lambda: self._step_font_size(-1), variant="ghost", font=("Tahoma", 8, "bold"), padx=6, pady=3)
        self._sz_dn_btn.pack(side=tk.RIGHT, padx=1)
        _NoteTooltip(self._sz_dn_btn, "ریزتر کردن متن", "کاهش اندازه فونت یک پله")

        add_sep()

        # Bold, Italic, Underline, Strikethrough
        self._bold_btn = _FlatButton(self._ribbon, text="B", command=lambda: self._toggle_flag("b"), variant="ghost", font=("Georgia", 10, "bold"), padx=8, pady=2)
        self._bold_btn.pack(side=tk.RIGHT, padx=1)
        _NoteTooltip(self._bold_btn, "ضخیم (Bold)", "روشن/خاموش روی متن انتخاب‌شده یا ادامه تایپ", "Ctrl+B")

        self._italic_btn = _FlatButton(self._ribbon, text="I", command=lambda: self._toggle_flag("i"), variant="ghost", font=("Georgia", 10, "italic"), padx=9, pady=2)
        self._italic_btn.pack(side=tk.RIGHT, padx=1)
        _NoteTooltip(self._italic_btn, "کج (Italic)", "روشن/خاموش روی متن انتخاب‌شده یا ادامه تایپ", "Ctrl+I")

        self._underline_btn = _FlatButton(self._ribbon, text="U", command=lambda: self._toggle_flag("u"), variant="ghost", font=("Georgia", 10, "underline"), padx=8, pady=2)
        self._underline_btn.pack(side=tk.RIGHT, padx=1)
        _NoteTooltip(self._underline_btn, "زیرخط (Underline)", "روشن/خاموش خط زیر متن", "Ctrl+U")

        self._strike_btn = _FlatButton(self._ribbon, text="S", command=lambda: self._toggle_flag("st"), variant="ghost", font=("Georgia", 10, "overstrike"), padx=8, pady=2)
        self._strike_btn.pack(side=tk.RIGHT, padx=1)
        _NoteTooltip(self._strike_btn, "خط‌خورده", "روشن/خاموش خط روی متن")

        add_sep()

        # Text Color & Highlight Color
        self._fg_btn = _FlatButton(self._ribbon, text="رنگ متن ▾", command=self._open_text_color_popup, variant="ghost", font=("Tahoma", 8, "bold"), padx=8, pady=3)
        self._fg_btn.pack(side=tk.RIGHT, padx=2)
        _NoteTooltip(self._fg_btn, "رنگ متن", "تغییر رنگ متن انتخاب‌شده یا ادامه تایپ")

        self._bg_btn = _FlatButton(self._ribbon, text="هایلایت ▾", command=self._open_highlight_color_popup, variant="ghost", font=("Tahoma", 8, "bold"), padx=8, pady=3)
        self._bg_btn.pack(side=tk.RIGHT, padx=2)
        _NoteTooltip(self._bg_btn, "هایلایت متن", "رنگ‌آمیزی پس‌زمینه متن انتخاب‌شده یا ادامه تایپ")

        add_sep()

        # Persistent Bullet List & Numbered List
        self._bullet_btn = _FlatButton(self._ribbon, text="• نقطه‌ای", command=lambda: self._toggle_list(_PFN_BULLET), variant="ghost", font=("Tahoma", 8), padx=8, pady=3)
        self._bullet_btn.pack(side=tk.RIGHT, padx=2)
        _NoteTooltip(self._bullet_btn, "لیست نقطه‌ای", "با هر Enter ادامه پیدا می‌کند؛ برای پایان دوباره کلیک کنید.")

        self._number_btn = _FlatButton(self._ribbon, text="1. عددی", command=lambda: self._toggle_list(_PFN_ARABIC), variant="ghost", font=("Tahoma", 8), padx=8, pady=3)
        self._number_btn.pack(side=tk.RIGHT, padx=2)
        _NoteTooltip(self._number_btn, "لیست عددی (۱، ۲، ۳...)", "با هر Enter شماره بعدی می‌سازد؛ برای پایان دوباره کلیک کنید.")

        add_sep()

        self._clear_fmt_btn = _FlatButton(self._ribbon, text="پاک‌سازی فرمت", command=self._clear_formatting, variant="ghost", font=("Tahoma", 8), padx=8, pady=3)
        self._clear_fmt_btn.pack(side=tk.RIGHT, padx=2)
        _NoteTooltip(self._clear_fmt_btn, "پاک‌سازی قالب‌بندی", "حذف بولد، رنگ و هایلایت و بازگشت به حالت ساده با فونت و سایز فعلی")

        self._ribbon_buttons = (
            self._sz_up_btn,
            self._sz_dn_btn,
            self._bold_btn,
            self._italic_btn,
            self._underline_btn,
            self._strike_btn,
            self._fg_btn,
            self._bg_btn,
            self._bullet_btn,
            self._number_btn,
            self._clear_fmt_btn,
        )

    def _build_editor(self) -> None:
        self._editor_wrap = tk.Frame(self)
        self._editor_wrap.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 10))

        editor_cls = _WinRichEdit if (sys.platform == "win32" and _MSFTEDIT_HANDLE) else _CrossPlatformRichEdit
        self._editor = editor_cls(
            self._editor_wrap,
            default_font=self._default_family,
            default_size=self._default_size,
            on_modified=self._schedule_autosave,
        )
        self._editor.pack(fill=tk.BOTH, expand=True)

    def toggle_formatting_bar(self) -> None:
        self._ribbon_visible = not self._ribbon_visible
        if self._ribbon_visible:
            self._ribbon.pack(fill=tk.X, padx=12, pady=(0, 6), before=self._editor_wrap)
        else:
            self._ribbon.pack_forget()
        self._ribbon_toggle_btn.set_active(self._ribbon_visible)
        self.style_settings_changed.emit(self.export_style_state())
        self._editor.focus_editor()

    # --- Formatting Ribbon Actions ---

    def _toggle_flag(self, flag: Literal["b", "i", "u", "st"]) -> None:
        effect_map = {"b": _CFE_BOLD, "i": _CFE_ITALIC, "u": _CFE_UNDERLINE, "st": _CFE_STRIKEOUT}
        kwarg_map = {"b": "bold", "i": "italic", "u": "underline", "st": "strike"}

        if self._editor.has_selection():
            # Toggle directly on the selected text without hijacking sticky typing settings
            cur_cf = self._editor.get_selection_charformat()
            is_on = bool(cur_cf.dwEffects & effect_map[flag])
            self._editor.apply_char_format(**{kwarg_map[flag]: not is_on})
            self._schedule_autosave()
        else:
            new_state = not bool(self._active_style[flag])
            self._active_style[flag] = new_state
            self._editor.apply_char_format(**{kwarg_map[flag]: new_state})
            self._refresh_ribbon_indicators()
            self.style_settings_changed.emit(self.export_style_state())

        self._editor.focus_editor()

    def _on_font_family_picked(self, _e: tk.Event) -> None:
        fam = self._fam_var.get()
        if not fam:
            return
        self._active_style["fam"] = fam
        has_sel = self._editor.has_selection()
        self._editor.apply_char_format(family=fam, update_default=(not has_sel))
        if has_sel:
            self._schedule_autosave()
        self.style_settings_changed.emit(self.export_style_state())
        self._editor.focus_editor()

    def _apply_font_size(self, size: int) -> None:
        clamped = max(10, min(32, int(size)))
        self._sz_var.set(str(clamped))
        self._active_style["sz"] = clamped
        has_sel = self._editor.has_selection()
        self._editor.apply_char_format(size_pt=clamped, update_default=(not has_sel))
        if has_sel:
            self._schedule_autosave()
        self.style_settings_changed.emit(self.export_style_state())
        self._editor.focus_editor()

    def _on_font_size_picked(self, _e: tk.Event) -> None:
        raw = self._sz_var.get()
        if raw.isdigit():
            self._apply_font_size(int(raw))

    def _step_font_size(self, delta: int) -> None:
        sizes = [int(s) for s in self.FONT_SIZES]
        cur = int(self._active_style["sz"])
        idx = min(range(len(sizes)), key=lambda i: abs(sizes[i] - cur))
        new_idx = max(0, min(len(sizes) - 1, idx + delta))
        self._apply_font_size(sizes[new_idx])

    def _open_text_color_popup(self) -> None:
        is_dark = self._palette.get("is_dark") == "1"
        colors = self.TEXT_COLORS_DARK if is_dark else self.TEXT_COLORS_LIGHT
        _ColorSwatchPopup(
            self._fg_btn,
            title="انتخاب رنگ متن",
            colors=colors,
            reset_label="رنگ پیش‌فرض تم",
            palette=self._palette,
            on_pick=self._apply_text_color,
        )

    def _apply_text_color(self, color_hex: Optional[str]) -> None:
        if self._editor.has_selection():
            self._editor.apply_char_format(fg_hex=color_hex, reset_fg=(color_hex is None))
            self._schedule_autosave()
        else:
            self._active_style["fg"] = color_hex
            self._editor.apply_char_format(fg_hex=color_hex, reset_fg=(color_hex is None))
            self._refresh_ribbon_indicators()
            self.style_settings_changed.emit(self.export_style_state())
        self._editor.focus_editor()

    def _open_highlight_color_popup(self) -> None:
        is_dark = self._palette.get("is_dark") == "1"
        colors = self.HIGHLIGHT_COLORS_DARK if is_dark else self.HIGHLIGHT_COLORS_LIGHT
        _ColorSwatchPopup(
            self._bg_btn,
            title="انتخاب رنگ هایلایت متن",
            colors=colors,
            reset_label="حذف هایلایت",
            palette=self._palette,
            on_pick=self._apply_highlight_color,
        )

    def _apply_highlight_color(self, color_hex: Optional[str]) -> None:
        if self._editor.has_selection():
            self._editor.apply_char_format(bg_hex=color_hex, reset_bg=(color_hex is None))
            self._schedule_autosave()
        else:
            self._active_style["bg"] = color_hex
            self._editor.apply_char_format(bg_hex=color_hex, reset_bg=(color_hex is None))
            self._refresh_ribbon_indicators()
            self.style_settings_changed.emit(self.export_style_state())
        self._editor.focus_editor()

    def _toggle_list(self, list_type: int) -> None:
        current_num = self._editor.get_selection_numbering()
        new_num = _PFN_NONE if current_num == list_type else list_type
        self._active_style["list"] = new_num
        self._editor.set_list_mode(new_num)
        self._refresh_ribbon_indicators()
        self._schedule_autosave()
        self._editor.focus_editor()

    def _clear_formatting(self) -> None:
        fam = str(self._active_style["fam"])
        sz = int(self._active_style["sz"])
        self._editor.clear_formatting(family=fam, size_pt=sz)
        if not self._editor.has_selection():
            self._active_style.update({"b": False, "i": False, "u": False, "st": False, "fg": None, "bg": None, "list": _PFN_NONE})
            self._refresh_ribbon_indicators()
            self.style_settings_changed.emit(self.export_style_state())
        self._schedule_autosave()
        self._editor.focus_editor()

    def _refresh_ribbon_indicators(self) -> None:
        self._bold_btn.set_active(bool(self._active_style["b"]))
        self._italic_btn.set_active(bool(self._active_style["i"]))
        self._underline_btn.set_active(bool(self._active_style["u"]))
        self._strike_btn.set_active(bool(self._active_style["st"]))
        self._fg_btn.set_active(bool(self._active_style["fg"]))
        self._bg_btn.set_active(bool(self._active_style["bg"]))
        self._bullet_btn.set_active(self._active_style["list"] == _PFN_BULLET)
        self._number_btn.set_active(self._active_style["list"] == _PFN_ARABIC)
        self._fam_var.set(str(self._active_style["fam"]))
        self._sz_var.set(str(self._active_style["sz"]))

    # --- Auto-Save & Persistence ---

    def _schedule_autosave(self) -> None:
        self._dirty = True
        self._status_label.configure(text="● در حال ویرایش...", fg=self._palette.get("warn", "#B7791F"))
        if self._save_after_id is not None:
            self.after_cancel(self._save_after_id)
        self._save_after_id = self.after(self.AUTOSAVE_DELAY_MS, self._emit_save)

    def _emit_save(self) -> None:
        self._save_after_id = None
        self._dirty = False
        plain = self._editor.get_plain_text()
        rtf = self._editor.get_rtf() if plain.strip() else None
        encoded = RichNoteCodec.encode_v2(plain, rtf, quotes=self._page_quotes)
        self.note_saved.emit(encoded)
        self._status_label.configure(text="✓ ذخیره شد", fg=self._palette.get("success", "#2E7D5B"))

    # --- Public NotePanel API (100% compatible with ui_viewer.py & main.py) ---

    def export_style_state(self) -> dict[str, Any]:
        return {
            "fam": str(self._active_style["fam"]),
            "sz": int(self._active_style["sz"]),
            "b": bool(self._active_style["b"]),
            "i": bool(self._active_style["i"]),
            "u": bool(self._active_style["u"]),
            "st": bool(self._active_style["st"]),
            "fg": self._active_style.get("fg"),
            "bg": self._active_style.get("bg"),
            "ribbon_visible": bool(self._ribbon_visible),
        }

    def restore_style_state(self, state: Any) -> None:
        """Restores sticky font, size, text/highlight formatting, and ribbon state silently."""
        if not isinstance(state, dict):
            return

        fam = state.get("fam")
        if isinstance(fam, str) and fam in self._available_fonts:
            self._active_style["fam"] = fam
        else:
            self._active_style["fam"] = self._default_family

        if "sz" in state:
            try:
                self._active_style["sz"] = max(10, min(32, int(state["sz"])))
            except (TypeError, ValueError):
                pass

        for flag in ("b", "i", "u", "st"):
            if isinstance(state.get(flag), bool):
                self._active_style[flag] = state[flag]

        for ckey in ("fg", "bg"):
            if ckey in state:
                val = state[ckey]
                if val is None or (isinstance(val, str) and val.startswith("#") and len(val) == 7):
                    self._active_style[ckey] = val

        want_ribbon = state.get("ribbon_visible")
        if isinstance(want_ribbon, bool):
            self._ribbon_visible = want_ribbon
            if want_ribbon and not self._ribbon.winfo_ismapped():
                self._ribbon.pack(fill=tk.X, padx=12, pady=(0, 6), before=self._editor_wrap)
            elif (not want_ribbon) and self._ribbon.winfo_ismapped():
                self._ribbon.pack_forget()
            self._ribbon_toggle_btn.set_active(self._ribbon_visible)

        self._editor._default_font = str(self._active_style["fam"])
        self._editor._default_size = int(self._active_style["sz"])
        if self._editor.is_ready:
            self._editor._apply_default_char_format(
                str(self._active_style["fam"]),
                int(self._active_style["sz"]),
                self._editor._fg_hex,
            )
            if not self._editor.has_selection():
                self._editor.apply_char_format(
                    family=str(self._active_style["fam"]),
                    size_pt=int(self._active_style["sz"]),
                    bold=bool(self._active_style["b"]),
                    italic=bool(self._active_style["i"]),
                    underline=bool(self._active_style["u"]),
                    strike=bool(self._active_style["st"]),
                    fg_hex=self._active_style.get("fg"),
                    reset_fg=(self._active_style.get("fg") is None),
                    bg_hex=self._active_style.get("bg"),
                    reset_bg=(self._active_style.get("bg") is None),
                )
        self._refresh_ribbon_indicators()

    def flush_save(self, force: bool = False) -> None:
        had_pending = self._save_after_id is not None
        if self._save_after_id is not None:
            self.after_cancel(self._save_after_id)
            self._save_after_id = None
        if self._editor.is_ready and (force or had_pending or self._dirty):
            self._emit_save()

    def set_note_content(self, raw_content: str, updated_label: str = "") -> None:
        """Loads plain-text, V1, or V2 RTF notes while preserving the user's sticky font & size."""
        if self._save_after_id is not None:
            self.after_cancel(self._save_after_id)
            self._save_after_id = None

        plain_text, rtf, self._page_quotes = RichNoteCodec.decode_with_quotes(raw_content)
        self._dirty = False
        self._active_style["list"] = _PFN_NONE
        self._editor.load_content(plain_text, rtf, active_style=self._active_style)
        self._refresh_ribbon_indicators()

        self._status_label.configure(
            text=f"آخرین ویرایش: {updated_label}" if updated_label else "",
            fg=self._palette.get("muted", "#6F6A62"),
        )

    def append_text(
        self,
        text: str,
        trailing_newline: bool = False,
        focus_after: bool = True,
    ) -> None:
        """Appends extracted/quoted text to the current page note and triggers autosave."""
        self._editor.append_text(
            text,
            active_style=self._active_style,
            trailing_newline=trailing_newline,
        )
        self._schedule_autosave()
        if focus_after:
            self._editor.focus_editor()

    @staticmethod
    def _make_compact_quote_snippet(full_text: str, max_chars: int = 100) -> str:
        """Builds a half-line preview showing the start and end of the quoted text."""
        norm = " ".join((full_text or "").split())
        budget = max(78, min(130, int(max_chars)))
        if len(norm) <= budget:
            return f"«{norm}»"

        half_budget = max(35, (budget - 7) // 2)
        words = norm.split(" ")
        if len(words) >= 8:
            head_parts: list[str] = []
            for w in words:
                cand = (" ".join(head_parts + [w])).strip()
                if len(cand) > half_budget and head_parts:
                    break
                head_parts.append(w)
                if len(cand) >= half_budget:
                    break

            tail_parts: list[str] = []
            for w in reversed(words):
                cand = (" ".join([w] + tail_parts)).strip()
                if len(cand) > half_budget and tail_parts:
                    break
                tail_parts.insert(0, w)
                if len(cand) >= half_budget:
                    break

            head = " ".join(head_parts).strip()
            tail = " ".join(tail_parts).strip()
            if head and tail and (len(head) + len(tail) + 5) < len(norm):
                return f"«{head} ... {tail}»"

        return f"«{norm[:half_budget].rstrip()} ... {norm[-half_budget:].lstrip()}»"

    def append_quote(self, full_text: str) -> None:
        """Inserts a themed half-width start...end quote bar while storing full text for export."""
        clean_full = " ".join((full_text or "").split())
        if not clean_full:
            return
        try:
            panel_w = self._editor.winfo_width()
        except Exception:
            panel_w = 0
        half_width_chars = int((panel_w * 0.50) / 5.5) if panel_w >= 400 else 100
        raw_snippet = self._make_compact_quote_snippet(clean_full, max_chars=half_width_chars)
        snippet = f"▍ {raw_snippet}"
        self._page_quotes[snippet] = clean_full
        self._page_quotes[raw_snippet] = clean_full

        quote_fg = self._palette.get("accent", "#2F5D8C")
        quote_bg = self._palette.get("checked_bg", "#E2EAF2")
        self._editor.append_styled_quote(
            snippet,
            quote_fg_hex=quote_fg,
            quote_bg_hex=quote_bg,
            active_style=self._active_style,
        )
        self._schedule_autosave()
        self._editor.focus_editor()

    def set_position_label(self, position: NotePosition) -> None:
        self._swap_btn.set_text("انتقال به بالا" if position == "bottom" else "انتقال به پایین")

    def focus_editor(self) -> None:
        self._editor.focus_editor()

    def apply_palette(self, p: dict[str, str]) -> None:
        self._palette = p
        surface = p.get("surface", "#FAF9F6")
        surface_alt = p.get("surface_alt", "#EFECE6")
        border = p.get("border", "#E2DFD7")

        self.configure(bg=surface)
        self._header.configure(bg=surface)
        self._editor_wrap.configure(bg=surface)
        self._ribbon.configure(bg=surface_alt, highlightbackground=border)
        for sep in self._ribbon_seps:
            sep.configure(bg=border)

        self._title_label.configure(bg=surface, fg=p.get("text", "#23211E"))
        self._status_label.configure(bg=surface, fg=p.get("muted", "#6F6A62"))
        self._editor.apply_palette(p, active_style=self._active_style)

        for btn in (self._hide_btn, self._save_btn, self._swap_btn, self._ribbon_toggle_btn):
            btn.apply_palette(p)
        for btn in self._ribbon_buttons:
            btn.apply_palette(p)
        self._ribbon_toggle_btn.set_active(self._ribbon_visible)
        self._refresh_ribbon_indicators()