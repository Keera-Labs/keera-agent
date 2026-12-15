from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

FontFamily = Literal["dank-mono", "fira-code", "monaco", "jetbrains-mono"]
OpenWith = Literal["keera", "vscode", "cursor", "zed", "jetbrains"]
DiffView = Literal["side", "inline"]
DiffCompare = Literal["base", "latest"]
DiffContext = Literal["3", "10", "all"]
WordWrap = Literal["off", "on", "diffs"]
TabSize = Literal["2", "4", "detect"]
ThemePreference = Literal["light", "dark", "system"]
SyntaxTheme = Literal["keera-light", "github-light", "vs", "vs-dark"]
AutoSaveMode = Literal["off", "delay", "switch"]
SendToAgentTarget = Literal["worktree", "ask"]
HidePattern = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Shortcut = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]

MIN_FONT_SIZE = 11
MAX_FONT_SIZE = 20


class EditorSettingsRequest(BaseModel):
    font_family: FontFamily
    font_size: int = Field(ge=MIN_FONT_SIZE, le=MAX_FONT_SIZE, strict=True)
    hide_hidden: bool = False
    hide_ignored: bool = False
    hidden_patterns: list[HidePattern] = Field(default_factory=list, max_length=50)
    open_with: OpenWith = "keera"
    open_worktree: bool = True
    diff_view: DiffView = "side"
    diff_compare: DiffCompare = "base"
    diff_context: DiffContext = "3"
    diff_hide_whitespace: bool = False
    word_wrap: WordWrap = "diffs"
    tab_size: TabSize = "detect"
    show_line_numbers: bool = True
    show_indent_guides: bool = True
    show_whitespace: bool = False
    show_minimap: bool = False
    theme: ThemePreference = "system"
    syntax_theme: SyntaxTheme = "keera-light"
    format_on_save: bool = True
    auto_save: AutoSaveMode = "delay"
    send_to_agent_shortcut: Shortcut = "⌘L"
    send_to_agent_target: SendToAgentTarget = "worktree"
    send_include_path: bool = True
