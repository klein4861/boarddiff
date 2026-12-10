from dataclasses import dataclass, field


@dataclass(frozen=True)
class Symbols:
    tool: str = "⏺"
    result: str = "⎿"
    ai: str = "✻"
    prompt: str = "❯"
    ok: str = "✓"
    fail: str = "✗"
    warn: str = "⚠"
    added: str = "+"
    removed: str = "-"
    modified: str = "~"


ASCII_SYMBOLS = Symbols(
    tool="*",
    result="|",
    ai="*",
    prompt=">",
    ok="OK",
    fail="X",
    warn="!",
    added="+",
    removed="-",
    modified="~",
)


@dataclass(frozen=True)
class Theme:
    accent: str = "#D97757"
    success: str = "#3FB950"
    danger: str = "#F85149"
    warning: str = "#D29922"
    muted: str = "#8B949E"
    symbols: Symbols = field(default_factory=Symbols)


THEME = Theme()
ASCII_THEME = Theme(symbols=ASCII_SYMBOLS)

_SEVERITY = {
    "high": ("高风险（HIGH）", "bold #F85149"),
    "medium": ("中风险（MED）", "bold #D29922"),
    "low": ("低风险（LOW）", "#8B949E"),
}


def symbols_for(ascii_symbols: bool) -> Symbols:
    return ASCII_SYMBOLS if ascii_symbols else THEME.symbols


def severity_label(severity: str) -> str:
    return _SEVERITY.get(severity.lower(), (severity, ""))[0]


def severity_style(severity: str) -> str:
    return _SEVERITY.get(severity.lower(), ("", ""))[1]
