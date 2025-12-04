import os
import importlib
import subprocess
import shutil 
import whisper
import certifi

os.environ.setdefault("SSL_CERT_FILE", certifi.where())
from config import WHISPER_BASE_MODEL_NAME, SPLIT_SEGMENTS, INSTAGRAM_CAPTION_OPTIONS
from logger_setup import get_logger

logger = get_logger(__name__)

def format_timestamp(seconds):
    millisec = int((seconds - int(seconds)) * 1000)
    seconds = int(seconds)
    hrs = seconds // 3600
    mins = (seconds % 3600) // 60
    secs = seconds % 60
    return f"{hrs:02}:{mins:02}:{secs:02},{millisec:03}"

def split_segment_to_chunks(segment_text, seg_start, seg_end, options):
    """Split a transcript segment into caption chunks according to options.

    Returns list of (text, chunk_start, chunk_end).
    """
    text = segment_text.strip()
    if not text:
        return []

    duration = max(0.0, float(seg_end) - float(seg_start))
    total_chars = len(text)
    # Guard against zero-length segments
    if total_chars == 0:
        return [(text, seg_start, seg_end)]

    words = text.split()
    chunks = []
    cur_words = []
    cur_chars = 0
    char_index = 0

    # allowed chars per chunk based on max_duration: if segment duration is
    # longer than options['max_duration'], the allowed characters for a
    # chunk that respects max_duration is proportionally smaller.
    max_chars = options.get("max_chars", INSTAGRAM_CAPTION_OPTIONS["max_chars"])
    max_words = options.get("max_words", INSTAGRAM_CAPTION_OPTIONS["max_words"])
    max_duration = options.get("max_duration", INSTAGRAM_CAPTION_OPTIONS["max_duration"])

    # If segment duration exceeds max_duration, compute a proportional
    # char limit so that each chunk roughly maps to <= max_duration.
    proportional_char_limit = None
    if duration > 0 and max_duration > 0 and duration > max_duration:
        proportional_char_limit = int(total_chars * (max_duration / duration))
        # ensure at least a few chars
        proportional_char_limit = max(10, proportional_char_limit)

    def flush_chunk(start_char_index, chunk_chars, chunk_words_list):
        # compute chunk start/end times proportionally to character positions
        nonlocal char_index
        if chunk_chars <= 0:
            return
        rel_start = start_char_index / total_chars
        rel_end = (start_char_index + chunk_chars) / total_chars
        chunk_start = seg_start + rel_start * duration
        chunk_end = seg_start + rel_end * duration
        chunks.append((" ".join(chunk_words_list), chunk_start, chunk_end))

    start_char_index = 0
    for w in words:
        wchars = len(w) + 1  # account for a following space when estimating
        # decide current limits
        allowed_chars = max_chars
        if proportional_char_limit is not None:
            allowed_chars = min(allowed_chars, proportional_char_limit)

        # If adding this word would exceed limits, flush current chunk
        if cur_words and (cur_chars + wchars > allowed_chars or len(cur_words) + 1 > max_words):
            flush_chunk(start_char_index, cur_chars, cur_words)
            start_char_index += cur_chars
            cur_words = []
            cur_chars = 0

        cur_words.append(w)
        cur_chars += wchars

    # flush remaining
    if cur_words:
        flush_chunk(start_char_index, cur_chars, cur_words)

    # enforce min_duration by merging too-short chunks with neighbor
    final_chunks = []
    for chunk in chunks:
        if not final_chunks:
            final_chunks.append(chunk)
            continue
        prev_text, prev_start, prev_end = final_chunks[-1]
        cur_text, cur_start, cur_end = chunk
        cur_dur = cur_end - cur_start
        if cur_dur < options.get("min_duration", INSTAGRAM_CAPTION_OPTIONS["min_duration"]):
            # merge with previous
            merged_text = prev_text + " " + cur_text
            merged_start = prev_start
            merged_end = cur_end
            final_chunks[-1] = (merged_text, merged_start, merged_end)
        else:
            final_chunks.append(chunk)

    return final_chunks

def generate_srt_from_audio(srt_output_path, audio_path, model_name=WHISPER_BASE_MODEL_NAME, split_segments=SPLIT_SEGMENTS, caption_options=INSTAGRAM_CAPTION_OPTIONS):
    """
    Generate SRT file from audio using Whisper model.
    
    :param audio_path: Path to the input audio file
    :param srt_output_path: Path to save the output SRT file
    :return: True if SRT generation is successful, else raises an exception
    """
    if not os.path.exists(audio_path):
        raise RuntimeError(f"Audio file '{audio_path}' not found for transcription.")
    try:
        importlib.reload(whisper)
        print("DEBUG: Whisper module reloaded successfully.")
    except NameError:
        print(
            "DEBUG: Whisper module was not previously loaded, proceeding with initial import."
        )
    try:
        logger.info(f"Loading Whisper model...")
        model = whisper.load_model(model_name)
        logger.info(f"Transcribing audio from {audio_path}...")
        result = model.transcribe(audio_path)
        
        logger.info(f"Generating SRT file at {srt_output_path}...")
        with open(srt_output_path, "w", encoding="utf-8") as srt_file:
            if split_segments:
                # Split segments into caption chunks
                all_chunks = []
                for segment in result["segments"]:
                    seg_text = segment["text"]
                    seg_start = segment["start"]
                    seg_end = segment["end"]
                    chunks = split_segment_to_chunks(seg_text, seg_start, seg_end, caption_options)
                    all_chunks.extend(chunks)
                
                # Write chunks to SRT
                for i, (text, start, end) in enumerate(all_chunks):
                    start_ts = format_timestamp(start)
                    end_ts = format_timestamp(end)
                    srt_file.write(f"{i+1}\n{start_ts} --> {end_ts}\n{text}\n\n")
            else:
                # Write original segments to SRT
                for i, segment in enumerate(result["segments"]):
                    start = format_timestamp(segment["start"])
                    end = format_timestamp(segment["end"])
                    text = segment["text"].strip()
                    srt_file.write(f"{i+1}\n{start} --> {end}\n{text}\n\n")
        
        logger.info(f"SRT file generated successfully at: {srt_output_path}")
        return srt_output_path
    except Exception as e:
        logger.error(f"Error generating SRT file: {e}")
        raise e