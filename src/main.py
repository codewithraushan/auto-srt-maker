from srt_generator import generate_srt_from_audio
from logger_setup import get_logger


logger = get_logger(__name__)


def start():
    logger.info("Application started")
    audio_path = "/Users/raushankumar/rk/auto_srt_maker/v1.mp4"
    srt_output_path = "/Users/raushankumar/rk/auto_srt_maker/output.srt"
    try:
        generate_srt_from_audio(srt_output_path, audio_path)
    except Exception as e:
        logger.error(f"Failed to generate SRT: {e}")
    
    # Application logic here
    logger.info("Application finished")

start()