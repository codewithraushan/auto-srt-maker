import os
import subprocess
import importlib
import tempfile
from typing import Optional
import whisper
from config import WhisperModel, SPLIT_SEGMENTS, CaptionPresets
import certifi

os.environ.setdefault("SSL_CERT_FILE", certifi.where())
from utils import format_timestamp, split_segment_to_chunks, get_logger

logger = get_logger(__name__)


def generate_srt_from_audio(
    srt_output_path,
    audio_path,
    model_name=WhisperModel.BASE,
    split_segments=SPLIT_SEGMENTS,
    caption_options=CaptionPresets.INSTAGRAM,
    progress_callback=None,
    chunk_size=10,
    language: Optional[str] = None,
    task: str = "transcribe",
):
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
    except Exception:
        pass

    try:
        # get audio duration (seconds)
        def _get_duration(path):
            try:
                cmd = [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    path,
                ]
                out = (
                    subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
                    .decode()
                    .strip()
                )
                return float(out)
            except Exception:
                return None

        duration = _get_duration(audio_path)

        logger.info(f"Loading Whisper model '{model_name}'...")
        # notify start (small percent) so UI can show progress immediately
        if progress_callback:
            progress_callback(1.0, duration)
        model = whisper.load_model(model_name)
        if progress_callback:
            # slight increase after model loaded
            progress_callback(3.0, duration)

        # If a progress callback is provided and audio is longer than chunk_size,
        # transcribe in chunks so we can report percent/ETA. Otherwise do single-shot.
        if progress_callback and duration and duration > chunk_size:
            logger.info(
                f"Transcribing audio in chunks (chunk_size={chunk_size}s), duration={duration}s..."
            )
            segments = []
            import time

            start_time = time.time()
            processed = 0.0
            idx = 0
            # number of chunks
            import math

            total_chunks = math.ceil(duration / float(chunk_size))
            for chunk_index in range(total_chunks):
                chunk_start = chunk_index * chunk_size
                this_dur = min(chunk_size, duration - chunk_start)
                fd, tmp_chunk = tempfile.mkstemp(suffix=".wav")
                os.close(fd)
                try:
                    # extract chunk to tmp_chunk
                    cmd = [
                        "ffmpeg",
                        "-y",
                        "-ss",
                        str(chunk_start),
                        "-t",
                        str(this_dur),
                        "-i",
                        audio_path,
                        "-acodec",
                        "pcm_s16le",
                        "-ar",
                        "16000",
                        "-ac",
                        "1",
                        tmp_chunk,
                    ]
                    subprocess.run(
                        cmd,
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    # transcribe chunk (pass through language/task if provided)
                    try:
                        res = model.transcribe(tmp_chunk, language=language, task=task)
                    except TypeError:
                        # older whisper versions may not accept keyword args; fallback
                        res = model.transcribe(tmp_chunk)
                    # adjust timestamps and collect
                    for seg in res.get("segments", []):
                        seg_copy = dict(seg)
                        seg_copy["start"] = seg_copy["start"] + chunk_start
                        seg_copy["end"] = seg_copy["end"] + chunk_start
                        segments.append(seg_copy)

                    processed += this_dur
                    elapsed = time.time() - start_time
                    percent = min(100.0, (processed / duration) * 100.0)
                    # estimate remaining: elapsed / processed * (duration - processed)
                    eta = None
                    if processed > 0:
                        eta = max(0.0, elapsed * (duration - processed) / processed)

                    # callback with percent and eta (seconds)
                    # allow exceptions from the callback (such as a cancellation
                    # exception) to propagate so callers can abort generation.
                    if progress_callback:
                        progress_callback(percent, eta)
                finally:
                    try:
                        if os.path.exists(tmp_chunk):
                            os.remove(tmp_chunk)
                    except Exception:
                        pass

            result = {"segments": segments}
        else:
            logger.info(f"Transcribing audio from {audio_path}...")
            try:
                result = model.transcribe(audio_path, language=language, task=task)
            except TypeError:
                result = model.transcribe(audio_path)
            # if have duration and callback, report 100%
            if progress_callback and duration:
                progress_callback(100.0, 0.0)

        logger.info(f"Generating SRT file at {srt_output_path}...")
        with open(srt_output_path, "w", encoding="utf-8") as srt_file:
            if split_segments:
                # Split segments into caption chunks
                all_chunks = []
                for segment in result["segments"]:
                    seg_text = segment["text"]
                    seg_start = segment["start"]
                    seg_end = segment["end"]
                    chunks = split_segment_to_chunks(
                        seg_text, seg_start, seg_end, caption_options
                    )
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


__all__ = ["generate_srt_from_audio"]
