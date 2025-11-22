import os
import importlib
import subprocess
import shutil  # Import shutil for file copying

# Ensure Python uses a valid CA bundle when downloading Whisper models.
# Some macOS/Python combinations raise SSL errors (self-signed certs).
try:
    import certifi

    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except Exception:
    # certifi not available in this environment — continue anyway.
    # If SSL errors occur when loading models, run: `pip install certifi`
    pass

import whisper


def format_timestamp(seconds):
    millisec = int((seconds - int(seconds)) * 1000)
    seconds = int(seconds)
    hrs = seconds // 3600
    mins = (seconds % 3600) // 60
    secs = seconds % 60
    return f"{hrs:02}:{mins:02}:{secs:02},{millisec:03}"


# Caption generation options (tweak these to control SRT chunking behavior)
# - max_chars: maximum characters in a single caption line/block
# - max_words: maximum words in a single caption block
# - max_duration: maximum seconds per caption block
# - min_duration: minimum seconds per caption block (to avoid extremely short timestamps)
CAPTION_OPTIONS = {
    "max_chars": 22,
    "max_words": 4,
    "max_duration": 1.8,
    "min_duration": 0.5,
}

"""
- preset
education 
CAPTION_OPTIONS = {
    "max_chars": 32,
    "max_words": 7,
    "max_duration": 2.8,
    "min_duration": 0.8,
}


conversational dialog
CAPTION_OPTIONS = {
    "max_chars": 30,
    "max_words": 6,
    "max_duration": 2.5,
    "min_duration": 0.7,
}


"""

# Toggle whether to split transcript segments into smaller caption chunks.
# Set to `False` to write each Whisper segment as a single SRT entry.
SPLIT_SEGMENTS = True


def extract_audio(video_path, audio_path):
    # Create a temporary local path for the video file
    local_video_path = os.path.join("/tmp", os.path.basename(video_path))

    print(
        f"Copying video from '{video_path}' to local temporary storage '{local_video_path}'..."
    )
    try:
        shutil.copyfile(video_path, local_video_path)
        print("Video copied successfully.")
    except Exception as e:
        print(f"Error copying video to local: {e}")
        return False

    command = [
        "ffmpeg",
        "-y",  # Overwrite output files without asking
        "-i",
        local_video_path,  # Use the local video path
        "-vn",  # No video
        "-acodec",
        "pcm_s16le",  # Audio codec
        "-ar",
        "16000",  # Audio sampling rate
        "-ac",
        "1",  # Mono audio
        audio_path,
    ]
    try:
        print(f"Running FFmpeg command: {' '.join(command)}")
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        print(f"Audio extracted successfully to: {audio_path}")
        if result.stdout:
            print("FFmpeg stdout:\n", result.stdout)
        if result.stderr:
            print("FFmpeg stderr:\n", result.stderr)
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error extracting audio: FFmpeg command failed.")
        print(f"Command: {' '.join(e.cmd)}")
        print(f"Return Code: {e.returncode}")
        print(f"FFmpeg stdout:\n{e.stdout}")
        print(f"FFmpeg stderr:\n{e.stderr}")
        return False
    except FileNotFoundError:
        print(
            "Error: 'ffmpeg' command not found. Please ensure ffmpeg is installed and in your PATH."
        )
        return False
    finally:
        # Clean up the local temporary video file
        if os.path.exists(local_video_path):
            os.remove(local_video_path)
            print(f"Cleaned up local temporary video file: {local_video_path}")


def _transcribe_and_write_srt(audio_path, srt_output):
    """
    Transcribes audio and writes the transcription to an SRT file.
    """
    if not os.path.exists(audio_path):
        raise RuntimeError(f"Audio file '{audio_path}' not found for transcription.")

    print("🤖 Loading Whisper model...")
    try:
        importlib.reload(whisper)
        print("DEBUG: Whisper module reloaded successfully.")
    except NameError:
        print(
            "DEBUG: Whisper module was not previously loaded, proceeding with initial import."
        )
    except Exception as e:
        print(f"DEBUG: Error reloading whisper module: {e}")

    model = whisper.load_model("small")  # Using a small model for efficiency

    print("🧠 Transcribing...")
    result = model.transcribe(audio_path)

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
        max_chars = options.get("max_chars", CAPTION_OPTIONS["max_chars"])
        max_words = options.get("max_words", CAPTION_OPTIONS["max_words"])
        max_duration = options.get("max_duration", CAPTION_OPTIONS["max_duration"])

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
            if cur_dur < options.get("min_duration", CAPTION_OPTIONS["min_duration"]):
                # merge with previous
                merged_text = prev_text + " " + cur_text
                merged_start = prev_start
                merged_end = cur_end
                final_chunks[-1] = (merged_text, merged_start, merged_end)
            else:
                final_chunks.append(chunk)

        return final_chunks

    print("✍ Writing SRT...")
    with open(srt_output, "w", encoding="utf-8") as f:
        counter = 1
        if SPLIT_SEGMENTS:
            for segment in result["segments"]:
                seg_start = float(segment["start"])
                seg_end = float(segment["end"])
                seg_text = segment["text"].strip()

                # split into chunks based on CAPTION_OPTIONS
                chunks = split_segment_to_chunks(seg_text, seg_start, seg_end, CAPTION_OPTIONS)
                for text, cstart, cend in chunks:
                    start = format_timestamp(cstart)
                    end = format_timestamp(cend)
                    f.write(f"{counter}\n{start} --> {end}\n{text}\n\n")
                    counter += 1
        else:
            # Write each Whisper segment as a single SRT entry without splitting
            for segment in result["segments"]:
                seg_start = float(segment["start"])
                seg_end = float(segment["end"])
                seg_text = segment["text"].strip()
                start = format_timestamp(seg_start)
                end = format_timestamp(seg_end)
                f.write(f"{counter}\n{start} --> {end}\n{seg_text}\n\n")
                counter += 1

    print("✅ SRT created!")
    print(f"📍 Saved at: {srt_output}")


def generate_srt_from_video(video_path, srt_output):
    """
    Generates an SRT file from a video file.
    """
    print("🎵 Extracting audio from video...")
    base_dir = os.path.dirname(video_path)  # Use dirname of video_path for temp audio

    if not os.path.exists(base_dir):
        print(f"Creating directory: {base_dir}")
        os.makedirs(base_dir, exist_ok=True)

    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Error: Input video file not found at '{video_path}'.")

    audio_path = os.path.join(base_dir, "temp_audio.wav")

    if not extract_audio(video_path, audio_path):
        raise RuntimeError(
            "Audio extraction failed. Please check the video_path and ffmpeg output."
        )

    try:
        _transcribe_and_write_srt(audio_path, srt_output)
    finally:
        if os.path.exists(audio_path):
            os.remove(audio_path)
            print(f"Cleaned up temporary audio file: {audio_path}")


def generate_srt_from_audio(audio_path, srt_output):
    """
    Generates an SRT file directly from an audio file.
    """
    print("🎤 Transcribing from audio file...")
    _transcribe_and_write_srt(audio_path, srt_output)
