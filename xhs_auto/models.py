from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

MAX_TAGS = 10


@dataclass
class NoteData:
    note_id: str
    title: str
    description: str
    tags: list[str]
    source_images: list[Path]

    def public_dict(self) -> dict:
        data = asdict(self)
        data["source_images"] = [path.name for path in self.source_images]
        return data


@dataclass
class RewriteData:
    title: str
    body: str
    tags: list[str]

    def public_dict(self) -> dict:
        return {
            "title": self.title,
            "body": self.body,
            "tags": self.tags[:MAX_TAGS],
        }


@dataclass
class RunState:
    note_id: str
    title: str
    image_mode: str
    source_image_count: int
    generated_image_count: int
    generated_images: list[str]
    draft_saved: bool
    published: bool = False
    product_attached: bool = False
