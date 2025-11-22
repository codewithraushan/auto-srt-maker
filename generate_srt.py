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

    print("✍ Writing SRT...")
    with open(srt_output, "w", encoding="utf-8") as f:
        for i, segment in enumerate(result["segments"], start=1):
            start = format_timestamp(segment["start"])
            end = format_timestamp(segment["end"])
            text = segment["text"].strip()

            f.write(f"{i}\n{start} --> {end}\n{text}\n\n")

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
