from typing import List, Tuple
from config import CaptionPresets
from utils import get_logger

logger = get_logger(__name__)


def format_timestamp(seconds: float) -> str:
    """
    Format seconds to SRT timestamp format (HH:MM:SS,mmm).
    :param seconds: Time in seconds
    :return: Formatted timestamp string
    """
    millisec = int((seconds - int(seconds)) * 1000)
    seconds = int(seconds)
    hrs = seconds // 3600
    mins = (seconds % 3600) // 60
    secs = seconds % 60
    return f"{hrs:02}:{mins:02}:{secs:02},{millisec:03}"


def split_segment_to_chunks(
    text: str,
    seg_start: float,
    seg_end: float,
    caption_options: CaptionPresets = CaptionPresets.INSTAGRAM,
) -> List[Tuple[str, float, float]]:
    """
    Split a transcript string into timed caption chunks based on preset options.

    Args:
        text (str): Raw segment text.
        seg_start (float): Start timestamp.
        seg_end (float): End timestamp.
        caption_options (CaptionPresets): Rules for splitting.

    Returns:
        list: List of (chunk_text, chunk_start_time, chunk_end_time).
    """
    text = text.strip()
    logger.debug(f"Splitting text: '{text}' using preset: {caption_options}")

    if not text:
        logger.debug("Empty text received — returning empty result.")
        return []

    duration = max(0.0, float(seg_end) - float(seg_start))
    total_chars = len(text)

    if total_chars == 0:
        return [(text, seg_start, seg_end)]

    words = text.split()
    chunks = []

    cur_words = []
    cur_chars = 0
    start_char_index = 0

    # Load settings
    max_chars = caption_options.max_chars
    max_words = caption_options.max_words
    max_duration = caption_options.max_duration
    min_duration = caption_options.min_duration

    # Dynamically adjust allowed characters if segment is long
    proportional_char_limit = None
    if duration > max_duration > 0:
        proportional_char_limit = max(10, int(total_chars * (max_duration / duration)))
        max_chars = min(max_chars, proportional_char_limit)

    def add_chunk(start_idx: int, length: int, words_list: List[str]):
        """Append chunk with proportional timing."""
        if length <= 0:
            return

        rel_start = start_idx / total_chars
        rel_end = (start_idx + length) / total_chars

        chunk_start = seg_start + rel_start * duration
        chunk_end = seg_start + rel_end * duration

        chunks.append((" ".join(words_list), chunk_start, chunk_end))

    # Build chunks
    for w in words:
        word_len = len(w) + 1  # include space

        if cur_words and (
            cur_chars + word_len > max_chars or len(cur_words) >= max_words
        ):
            add_chunk(start_char_index, cur_chars, cur_words)
            start_char_index += cur_chars
            cur_words, cur_chars = [], 0

        cur_words.append(w)
        cur_chars += word_len

    # Flush last chunk
    if cur_words:
        add_chunk(start_char_index, cur_chars, cur_words)

    # Merge short chunks to respect min duration rule
    final_chunks = []
    for chunk in chunks:
        if not final_chunks:
            final_chunks.append(chunk)
            continue

        prev_text, prev_start, _ = final_chunks[-1]
        cur_text, cur_start, cur_end = chunk

        if (cur_end - cur_start) < min_duration:
            final_chunks[-1] = (f"{prev_text} {cur_text}", prev_start, cur_end)
        else:
            final_chunks.append(chunk)

    return final_chunks


__all__ = ["format_timestamp", "split_segment_to_chunks"]
