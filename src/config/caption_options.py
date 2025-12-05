from dataclasses import dataclass


@dataclass(frozen=True)
class CaptionConfig:
    max_chars: int
    max_words: int
    max_duration: float
    min_duration: float


class CaptionPresets:
    INSTAGRAM = CaptionConfig(22, 4, 1.8, 0.5)
    EDUCATIONAL = CaptionConfig(32, 7, 2.8, 0.8)
    CONVERSATIONAL = CaptionConfig(30, 6, 2.5, 0.7)


__all__ = ["CaptionPresets", "CaptionConfig"]
