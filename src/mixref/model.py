"""Validated, portable project inputs and serializable analysis settings."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json
import math

MODES = ("quick", "complete", "deep")


@dataclass(frozen=True)
class Section:
    """Named, explicitly selected comparable regions in two different songs."""
    name: str
    target: tuple[float, float]
    reference: tuple[float, float]

    def __post_init__(self):
        for pair in (self.target, self.reference):
            if len(pair) != 2 or not all(math.isfinite(float(v)) for v in pair) or not 0 <= pair[0] < pair[1]:
                raise ValueError(f"Invalid section {self.name}: use [start, end] seconds")
        if not self.name.strip():
            raise ValueError("Section name must not be empty")


@dataclass(frozen=True)
class Song:
    """One mix and explicitly mapped stems. Alignment is an operator assertion."""
    mix: Path
    stems: dict[str, Path] = field(default_factory=dict)
    aligned: bool = False
    separated: bool = False

    def __post_init__(self):
        if any(not key.strip() for key in self.stems):
            raise ValueError("Stem roles must not be empty")
        if len({key.casefold() for key in self.stems}) != len(self.stems):
            raise ValueError("Duplicate stem roles (case-insensitive)")
        if len(set(self.stems.values())) != len(self.stems):
            raise ValueError("One file cannot represent multiple roles")
        if self.mix in self.stems.values():
            raise ValueError("A full mix cannot also be a stem")


@dataclass(frozen=True)
class Project:
    """Reusable project definition; paths are resolved against the manifest directory."""
    name: str
    target: Song
    reference: Song
    sections: tuple[Section, ...] = ()

    @classmethod
    def from_dict(cls, data: dict, base: Path = Path.cwd()) -> Project:
        """Parse manifest data, resolving paths without copying or modifying audio."""
        def resolve(value):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Audio paths must be nonempty strings")
            path = Path(value).expanduser()
            return (path if path.is_absolute() else base / path).resolve()

        def song(obj):
            stems = {str(k).strip().casefold(): resolve(v) for k, v in obj.get("stems", {}).items()}
            if len(stems) != len(obj.get("stems", {})):
                raise ValueError("Duplicate stem roles after normalization")
            for flag in ("aligned", "separated"):
                if flag in obj and not isinstance(obj[flag], bool):
                    raise ValueError(f"{flag} must be a boolean")
            return Song(resolve(obj["mix"]), stems, obj.get("aligned", False), obj.get("separated", False))

        sections = tuple(Section(str(s["name"]), tuple(map(float, s["target"])), tuple(map(float, s["reference"]))) for s in data.get("sections", []))
        if len({s.name for s in sections}) != len(sections):
            raise ValueError("Duplicate section names")
        return cls(str(data.get("name", "Untitled comparison")), song(data["target"]), song(data["reference"]), sections)

    @classmethod
    def load(cls, path: Path) -> Project:
        """Read a JSON project manifest."""
        path = Path(path).expanduser().resolve()
        return cls.from_dict(json.loads(path.read_text()), path.parent)

    def as_dict(self) -> dict:
        """Return an absolute-path manifest suitable for reopening."""
        def song(s):
            return {"mix": str(s.mix), "stems": {k: str(v) for k, v in s.stems.items()}, "aligned": s.aligned, "separated": s.separated}
        return {"name": self.name, "target": song(self.target), "reference": song(self.reference), "sections": [dict(name=s.name, target=list(s.target), reference=list(s.reference)) for s in self.sections]}


@dataclass(frozen=True)
class Settings:
    """Measurement options included in every cache identity."""
    mode: str = "complete"
    match_lufs: float = -23.0
    threads: int = 1

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"Unknown mode: {self.mode}")
        if not math.isfinite(self.match_lufs) or not -50 <= self.match_lufs <= -5:
            raise ValueError("Match LUFS must be between -50 and -5")
        if not 1 <= self.threads <= 16:
            raise ValueError("Threads must be between 1 and 16")
