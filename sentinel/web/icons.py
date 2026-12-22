"""Line icons drawn on a 24 by 24 grid. Inline SVG, so they follow the text colour."""

from __future__ import annotations

from markupsafe import Markup

_ICONS = {
    "brain": '<circle cx="12" cy="12" r="3"/><circle cx="5" cy="5.5" r="2"/><circle '
    'cx="19" cy="6.5" r="2"/><circle cx="18" cy="19" r="2"/><circle cx="5.5" cy="18" r="2"/>'
    '<path d="M6.5 7l3.3 3M17.3 7.7l-2.8 2.4M16.6 17.6l-2.4-3.3M7.1 16.8l2.7-2.7"/>',
    "dashboard": '<rect x="3.5" y="3.5" width="7" height="9" rx="1.5"/><rect x="13.5" y="3.5" '
    'width="7" height="5" rx="1.5"/><rect x="13.5" y="11.5" width="7" height="9" rx="1.5"/>'
    '<rect x="3.5" y="15.5" width="7" height="5" rx="1.5"/>',
    "lab": '<path d="M9.5 3.5h5M10.5 3.5v6L5 18.3a1.5 1.5 0 0 0 1.3 2.2h11.4a1.5 1.5 0 0 0 '
    '1.3-2.2L13.5 9.5v-6M7.8 14.5h8.4"/>',
    "book": '<path d="M12 6.5c-2-1.6-4.8-2-8.5-2v13.5c3.7 0 6.5.4 8.5 2 2-1.6 4.8-2 '
    '8.5-2V4.5c-3.7 0-6.5.4-8.5 2zM12 6.5V20"/>',
    "chat": '<path d="M20.5 12a7.5 7.5 0 0 1-7.5 7.5H4.5l1.6-2.9A7.5 7.5 0 1 1 '
    '20.5 12z"/><path d="M9.5 10.5h7M9.5 14h4"/>',
    "compare": '<path d="M4 20.5h16M6.5 20V11M12 20V4.5M17.5 20v-6"/>',
    "cases": '<rect x="5" y="4.5" width="14" height="16" rx="2"/><path d="M9.5 3h5v3h-5zM8.5 '
    '11.5l1.2 1.2 2-2.2M8.5 16.5h3M14 12h2M14 16.5h2"/>',
    "risk": '<path d="M12 4 2.9 19.5h18.2zM12 10v4.5M12 17v.1"/>',
    "review": '<circle cx="9.5" cy="8" r="3.5"/><path d="M3 20c0-3.6 2.9-6 6.5-6 1.2 0 '
    '2.3.3 3.2.7M14.5 18l2.2 2.2 4.3-4.6"/>',
    "report": '<path d="M6 3.5h8l4.5 4.5v12.5H6zM13.5 3.8V8.5h4.7M9 12.5h6M9 16h4"/>',
    "audit": '<path d="M4 12a8 8 0 1 0 2.6-5.9L4 8.5M4 4v4.5h4.5M12 8v4.3l3 1.7"/>',
    "method": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.7v.1"/>',
    "settings": '<path d="M4 7h9M17 7h3M4 12h3M11 12h9M4 17h7M15 17h5"/><circle cx="15" cy="7" '
    'r="2"/><circle cx="9" cy="12" r="2"/><circle cx="13" cy="17" r="2"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "panel": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M9.5 4.5v15"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2'
    'M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4"/>',
    "moon": '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "alert": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5.5M12 16v.1"/>',
    "minus": '<path d="M6 12h12"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5.2l3.3 2"/>',
    "download": '<path d="M12 4v11M7.5 11l4.5 4.5 4.5-4.5M4.5 19.5h15"/>',
    "upload": '<path d="M12 16V5M7.5 9.5 12 5l4.5 4.5M4.5 19.5h15"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "back": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "chevron": '<path d="M9 5.5l6.5 6.5L9 18.5"/>',
    "help": '<circle cx="12" cy="12" r="8.5"/><path d="M9.7 9.5a2.4 2.4 0 1 1 3.5 2.1c-.8'
    '.5-1.2 1-1.2 1.9M12 16.5v.1"/>',
    "logout": '<path d="M14 4.5H6v15h8M10.5 12H21M17.5 8.5 21 12l-3.5 3.5"/>',
    "key": '<circle cx="8" cy="15.5" r="4"/><path d="M11 12.5l8.5-8.5M16 7.5l2.5 2.5"/>',
    "people": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 '
    '6.5 6M15.5 4.8a3.5 3.5 0 0 1 0 6.4M18 14.8c2.1.9 3.5 2.8 3.5 5.2"/>',
    "folder": '<path d="M3.5 18.5v-13H9l2.5 2.5h9v10.5z"/>',
    "plug": '<path d="M9 3.5v5M15 3.5v5M6.5 8.5h11v3a5.5 5.5 0 0 1-11 0zM12 17v4"/>',
    "cpu": '<rect x="6.5" y="6.5" width="11" height="11" rx="1.5"/><path d="M10 10h4v4h-4zM9.5 '
    "3.5v3M14.5 3.5v3M9.5 17.5v3M14.5 17.5v3M3.5 9.5h3M3.5 14.5h3M17.5 9.5h3"
    'M17.5 14.5h3"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 '
    '0v2.5M12 14.5v2"/>',
    "target": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" '
    'cy="12" r=".6"/>',
    "trend": '<path d="M3.5 17l6-6 4 4 7-8M15.5 7h5v5"/>',
    "repeat": '<path d="M4.5 11a7.5 7.5 0 0 1 13-4.5l2 2M19.5 4v4.5H15M19.5 13a7.5 '
    '7.5 0 0 1-13 4.5l-2-2M4.5 20v-4.5H9"/>',
    "trash": '<path d="M4.5 6.5h15M9 6.5V4h6v2.5M6.5 6.5l.8 13.5h9.4l.8-13.5M10 '
    '10.5v5.5M14 10.5v5.5"/>',
    "tool": '<path d="M14.5 7.5a4 4 0 0 1 5-3.9l-2.5 2.5.9 2 2 .9 2.5-2.5a4 4 0 0 1-5.6 '
    '4.6L8.5 19.4a2 2 0 0 1-2.9-2.9l8.3-8.3z"/>',
}


def icon(name: str, kind: str = "") -> Markup:
    """Decorative: always pair it with text or an aria-label."""
    extra = f" {kind}" if kind else ""
    return Markup(  # nosec B704 - constant markup from the table above
        f'<svg class="icon{extra}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        f"{_ICONS[name]}</svg>"
    )


LOGO = Markup(  # nosec B704
    '<svg class="logo" viewBox="0 0 32 32" aria-hidden="true" focusable="false">'
    '<rect class="logo-bg" width="32" height="32" rx="8"/>'
    '<path class="logo-line" d="M16 6.5 24.5 9.5v6.2c0 5-3.4 8.3-8.5 10.3-5.1-2-8.5-'
    '5.3-8.5-10.3V9.5z"/><path class="logo-tick" d="M11.8 15.9l3.1 3.1 5.5-6"/></svg>'
)
