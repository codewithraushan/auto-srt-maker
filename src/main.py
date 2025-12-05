import os
import sys

# Ensure the `src` directory is on sys.path so package imports work when
# running this file directly (python3 src/main.py)
ROOT = os.path.dirname(__file__)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from srt_generator import generate_srt_from_audio
from utils import get_logger


logger = get_logger(__name__)


def start():
    logger.info("Application started")
    audio_path = "/Users/raushankumar/Downloads/vid1.mp4"
    srt_output_path = "/Users/raushankumar/rk/auto_srt_maker/output.srt"
    try:
        generate_srt_from_audio(srt_output_path, audio_path)
    except Exception as e:
        logger.error(f"Failed to generate SRT: {e}")

    # Application logic here
    logger.info("Application finished")


if __name__ == "__main__":
    start()
