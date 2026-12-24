"""Colours shared by the tables and charts."""

from reportlab.lib.colors import Color, HexColor

from clubrator.core.models import SwingType

INK = HexColor(0x191919)
MUTED = HexColor(0x666666)
AXIS = HexColor(0x999999)
GRID = HexColor(0xE5E5E5)
SWING_COLOURS: dict[SwingType | None, Color] = {
    SwingType.QUARTER: HexColor(0x257DE0),
    SwingType.HALF: HexColor(0xF47230),
    SwingType.FULL: HexColor(0x00B894),
    None: HexColor(0x8C8C8C),
}
