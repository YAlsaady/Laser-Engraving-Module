"""Render a simple card preview from G-code motion lines."""

from __future__ import annotations

import re

from PIL import Image, ImageDraw


class GCodePreview:
    def __init__(
        self,
        *,
        card_width_mm: float = 85,
        card_height_mm: float = 54,
        scale: int = 8,
        background: str = "#FFFFFF",
        foreground: str = "#000000",
        line_width: int = 1,
        offset: tuple[float, float] = (4, 86),
    ) -> None:
        self.card_width_mm = card_width_mm
        self.card_height_mm = card_height_mm
        self.scale = scale
        self.background = background
        self.foreground = foreground
        self.line_width = line_width
        self.offset = (float(offset[0]), float(offset[1]))

    def set_offset(self, x: float, y: float) -> None:
        self.offset = (float(x), float(y))

    def generate(self, gcode: str) -> Image.Image:
        image = Image.new(
            "RGB",
            (
                int(self.card_width_mm * self.scale),
                int(self.card_height_mm * self.scale),
            ),
            self.background,
        )
        draw = ImageDraw.Draw(image)
        current = (0.0, 0.0)
        x = y = 0.0
        absolute = True
        power_on = False
        power = 0

        for raw_line in gcode.splitlines():
            line = raw_line.strip()
            if not line or line.startswith((";", "$H")):
                continue
            line = self._normalise_origin(line)

            if line.startswith("G90"):
                absolute = True
            elif line.startswith("G91"):
                absolute = False
            elif line.startswith(("M3", "M4")):
                power_on = True
            elif line.startswith("M5"):
                power_on = False

            if not line.startswith(("G0", "G00", "G1", "G01", "M3")):
                continue

            for axis, raw_value in re.findall(
                r"([XYS])([-+]?(?:\d+(?:\.\d*)?|\.\d+))",
                line,
            ):
                value = float(raw_value)
                if axis == "X":
                    value *= self.scale
                    x = value if absolute else x + value
                elif axis == "Y":
                    value *= self.scale
                    y = value if absolute else y + value
                else:
                    power = int(value)

            new_position = (x, y)
            if line.startswith(("G1", "G01", "M3")) and power_on and power > 0:
                draw.line(
                    [current, new_position],
                    fill=self.foreground,
                    width=self.line_width,
                )
            current = new_position

        return image.transpose(method=Image.Transpose.FLIP_TOP_BOTTOM)

    def _normalise_origin(self, line: str) -> str:
        x, y = self.offset
        return line.replace(f"X{x}Y{y}F5000S0", "X0Y0F5000S0")

