"""Generate personalised card G-code from the existing template assets."""

from __future__ import annotations

import re
from pathlib import Path

from .errors import GCodeError


VARIANTS: dict[str, dict[str, object]] = {
    "hs": {
        "title": (35, "2.5"),
        "name": (31, "4"),
        "division": (27, "2.5"),
        "job_title": (24, "2.5"),
        "phone": (17, "2.5"),
        "fax": (14, "2.5"),
        "email": (10, "2.5"),
        "x_offset": 5,
    },
    "blank": {
        "title": (35, "2.5"),
        "name": (31, "4"),
        "division": (27, "2.5"),
        "job_title": (24, "2.5"),
        "phone": (17, "2.5"),
        "fax": (14, "2.5"),
        "email": (10, "2.5"),
        "x_offset": 5,
    },
    "hs-simple": {
        "title": (41.1, "2.5"),
        "name": (20, "4"),
        "division": (40.5, "4"),
        "x_offset": 5,
    },
    "zdin": {
        "name": (48, "4"),
        "job_title": (44, "2.5"),
        "phone": (9.8, "2.5"),
        "email": (6.3, "2.5"),
        "x_offset": 1.3,
    },
    "icps2025": {
        "name": (20, "4"),
        "division": (10, "2.5"),
        "job_title": (10, "2.5"),
        "x_offset": 5,
    },
    "icps2025V2": {
        "name": (20, "4"),
        "division": (10, "2.5"),
        "job_title": (10, "2.5"),
        "x_offset": 5,
    },
    "icps2025Blank": {
        "name": (20, "4"),
        "division": (10, "2.5"),
        "job_title": (10, "2.5"),
        "x_offset": 5,
    },
    "icps2025Logo": {
        "name": (20, "4"),
        "division": (10, "2.5"),
        "job_title": (10, "2.5"),
        "x_offset": 5,
    },
}

FONT_SPACING = {
    "4": (1.5, 0.4),
    "2.5": (0.962, 0.267),
}

CHARACTER_FILENAMES = {
    ".": "dot",
    ":": "ddot",
    "/": "slash",
    "\\": "backslash",
}


class GCodeGenerator:
    """Compose template and character G-code without suppressing input errors."""

    def __init__(
        self,
        asset_dir: str | Path,
        *,
        variant: str = "hs",
        offset: tuple[float, float] = (4, 86),
    ) -> None:
        self.asset_dir = Path(asset_dir).expanduser().resolve()
        self.letters_dir = self.asset_dir / "Letters"
        self.templates_dir = self.asset_dir / "Templates"
        self.variant = variant
        self.offset = (float(offset[0]), float(offset[1]))
        self.generated_code = ""
        self._metrics_cache: dict[str, dict[str, tuple[float, float]]] = {}

    @property
    def available_variants(self) -> tuple[str, ...]:
        return tuple(VARIANTS)

    def set_offset(self, x: float, y: float) -> None:
        self.offset = (float(x), float(y))

    def generate(
        self,
        *,
        variant: str,
        title: str = "",
        name: str = "",
        division: str = "",
        job_title: str = "",
        phone: str = "",
        fax: str = "",
        email: str = "",
    ) -> str:
        selected_variant = variant or self.variant
        if selected_variant not in VARIANTS:
            available = ", ".join(self.available_variants)
            raise GCodeError(
                f"Unknown G-code variant {selected_variant!r}; available: {available}"
            )

        template_path = self.templates_dir / f"{selected_variant}.gc"
        try:
            template = template_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise GCodeError(
                f"Could not read G-code template {template_path}: {exc}"
            ) from exc

        self.variant = selected_variant
        definition = VARIANTS[selected_variant]
        code_parts = [self._origin_prefix(), template]
        fields = {
            "title": title,
            "name": name,
            "division": division,
            "job_title": job_title,
            "phone": phone,
            "fax": fax,
            "email": email,
        }

        for field_name, value in fields.items():
            if not value or field_name not in definition:
                continue
            code_parts.append(
                self._text_code(
                    field_name,
                    str(value),
                    definition,
                )
            )

        self.generated_code = self._clean("".join(code_parts))
        return self.generated_code

    def _origin_prefix(self) -> str:
        x, y = self.offset
        return f"$H\nG90\nG1 X{round(x, 3)}Y{round(y, 3)}F5000S0\nG91\nG1\n"

    def _text_code(
        self,
        field_name: str,
        text: str,
        definition: dict[str, object],
    ) -> str:
        field = definition[field_name]
        if not isinstance(field, tuple):
            raise GCodeError(f"Invalid layout definition for {field_name!r}")
        y_offset, font_size = field
        font_size = str(font_size)
        metrics = self._metrics(font_size)
        x_offset = definition["x_offset"]
        x, y = self.offset
        parts = [
            f"G90\nG1 X{round(x, 3)}Y{round(y, 3)}F5000S0\nG91\nG1",
            f"X{x_offset}Y{y_offset}S0\n",
        ]
        pending_space = 0.0

        for character in text:
            if character == " ":
                pending_space += FONT_SPACING[font_size][0]
                continue

            filename = CHARACTER_FILENAMES.get(character, character)
            letter_path = self.letters_dir / font_size / f"{filename}.gc"
            if filename not in metrics or not letter_path.is_file():
                raise GCodeError(
                    f"Character {character!r} is not available in font {font_size}"
                )

            try:
                letter = letter_path.read_text(encoding="utf-8")
            except OSError as exc:
                raise GCodeError(
                    f"Could not read character G-code {letter_path}: {exc}"
                ) from exc

            width, initial_y = metrics[filename]
            parts.append(f"G0 X{round(pending_space, 3)}Y{round(-initial_y, 3)}\n")
            parts.append(letter)
            if not letter.endswith("\n"):
                parts.append("\n")
            parts.append(
                f"G0 X{round(width + FONT_SPACING[font_size][1], 3)}"
                f"Y{round(initial_y, 3)}\n"
            )
            pending_space = 0.0

        return "".join(parts)

    def _metrics(self, font_size: str) -> dict[str, tuple[float, float]]:
        if font_size in self._metrics_cache:
            return self._metrics_cache[font_size]

        font_dir = self.letters_dir / font_size
        if not font_dir.is_dir():
            raise GCodeError(f"G-code font directory does not exist: {font_dir}")

        metrics: dict[str, tuple[float, float]] = {}
        for letter_path in sorted(font_dir.glob("*.gc")):
            metrics[letter_path.stem] = self._measure_character(letter_path)
        self._metrics_cache[font_size] = metrics
        return metrics

    @staticmethod
    def _measure_character(path: Path) -> tuple[float, float]:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise GCodeError(f"Could not inspect character G-code {path}: {exc}") from exc

        x = y = max_x = initial_y = 0.0
        absolute = True
        power_on = False
        power = 0
        first_rapid_y = True

        for raw_line in lines:
            line = raw_line.strip()
            if not line or line.startswith(";"):
                continue
            if line.startswith("G90"):
                absolute = True
            elif line.startswith("G91"):
                absolute = False
            elif line.startswith(("M3", "M4")):
                power_on = True
            elif line.startswith("M5"):
                power_on = False

            if not line.startswith(("G0", "G00", "G1", "G01")):
                continue

            for axis, raw_value in re.findall(
                r"([XYS])([-+]?(?:\d+(?:\.\d*)?|\.\d+))",
                line,
            ):
                value = float(raw_value)
                if axis == "X":
                    x = value if absolute else x + value
                elif axis == "Y":
                    if line.startswith(("G0", "G00")) and first_rapid_y:
                        initial_y = value
                        first_rapid_y = False
                    y = value if absolute else y + value
                else:
                    power = int(value)

            if line.startswith(("G1", "G01")) and power_on and power > 0:
                max_x = max(max_x, x)

        return round(max_x, 3), round(initial_y, 3)

    @staticmethod
    def _clean(code: str) -> str:
        for fragment in (
            "M2\n",
            "M8\n",
            "M9\n",
            "G00 G17 G40 G21 G54\n",
        ):
            code = code.replace(fragment, "")
        return f"G00 G17 G40 G21 G54\nM4\n{code.rstrip()}\nG1 S0\nM5\nM2"

