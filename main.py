import os

from generate_srt import generate_srt_from_video

video_path = "/Users/raushankumar/rk/auto_srt_maker/v1.mp4"
base_dir = os.path.dirname(video_path)
output_srt = os.path.join(base_dir, os.path.splitext(os.path.basename(video_path))[0] + ".srt")

print(f"Using video_path: {video_path}")
print(f"Output SRT will be saved to: {output_srt}")

# Test generate_srt_from_video function
generate_srt_from_video(video_path, output_srt)