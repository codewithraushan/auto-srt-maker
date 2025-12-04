import os
import shutil
import subprocess
import yt_dlp
from logger_setup import get_logger

logger = get_logger(__name__)


def extract_audio_from_video(video_path, audio_path= "extracted_audio.wav"):
    """
    Extract audio from a video file using FFmpeg.
    
    :param video_path: Path to the input video file
    :param audio_path: Path to save the extracted audio file
    :return: True if extraction is successful, else raises an exception
    """
    # Create a temporary local path for the video file
    local_video_path = os.path.join("/tmp", os.path.basename(video_path))

    logger.info(
        f"Copying video from '{video_path}' to local temporary storage '{local_video_path}'..."
    )
    try:
        shutil.copyfile(video_path, local_video_path)
        logger.info("Video copied successfully.")
    except Exception as e:
        logger.error(f"Error copying video to local: {e}")
        raise e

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
        logger.info(f"Running FFmpeg command: {' '.join(command)}")
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        logger.info(f"Audio extracted successfully from {local_video_path} to: {audio_path}")
        if result.stdout:
            logger.info("FFmpeg stdout:\n" + result.stdout)
        if result.stderr:
            logger.info("FFmpeg stderr:\n" + result.stderr)
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Error extracting audio: FFmpeg command failed.")
        logger.error(f"Command: {' '.join(e.cmd)}")
        logger.error(f"Return Code: {e.returncode}")
        logger.error(f"FFmpeg stdout:\n{e.stdout}")
        logger.error(f"FFmpeg stderr:\n{e.stderr}")
        raise e 
    except FileNotFoundError:
        logger.error(
            "Error: 'ffmpeg' command not found. Please ensure ffmpeg is installed and in your PATH."
        )
        raise e
    finally:
        # Clean up the local temporary video file
        if os.path.exists(local_video_path):
            os.remove(local_video_path)
            logger.info(f"Cleaned up local temporary video file: {local_video_path}")

def download_youtube_video(video_url, output_filename="downloaded_video.mp4",  output_dir="/tmp",):
    """
    Download a youtube video using yt_dlp from the given URL.
    
    :param video_url: youtube video URL
    :param output_filename: output filename for the downloaded video
    :param output_dir: directory to save the downloaded video
    :return: path to the downloaded video file
    """
    output_path = os.path.join(output_dir, output_filename)

    ydl_opts = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": output_path,
        "noplaylist": True,
    }

    logger.info(f"Downloading video from {video_url} to {output_path}...")
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([video_url])
        logger.info(f"Video downloaded successfully from url : {video_url} to: {output_path}")
        return output_path
    except Exception as e:
        logger.error(f"Error downloading video from url {video_url}: {e}")
        raise e