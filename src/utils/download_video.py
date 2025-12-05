import os
import yt_dlp
from utils import get_logger

logger = get_logger()


def download_youtube_video(
    video_url: str,
    output_filename: str = "downloaded_video.mp4",
    output_dir: str = "/tmp",
) -> str:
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
        logger.info(
            f"Video downloaded successfully from url : {video_url} to: {output_path}"
        )
        return output_path
    except Exception as e:
        logger.error(f"Error downloading video from url {video_url}: {e}")
        raise e


__all__ = ["download_youtube_video"]
