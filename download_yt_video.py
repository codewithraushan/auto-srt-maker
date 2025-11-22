import os
import yt_dlp

video_url = "https://www.youtube.com/watch?v=ZDXyBAzApH8"  # Blender's Open Movie Project - Sintel Trailer
output_dir = "/tmp"
output_filename = "v1.mp4"
output_path = os.path.join(output_dir, output_filename)

ydl_opts = {
    "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
    "outtmpl": output_filename,
    "noplaylist": True,
}

print(f"Downloading video from {video_url} to {output_path}...")
with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    ydl.download([video_url])

print(f"Video downloaded to: {output_path}")

# # Update video_path to the new local video file
# video_path = output_path
# output_srt = os.path.join(
#     output_dir, os.path.splitext(os.path.basename(video_path))[0] + ".srt"
# )

print(f"Updated video_path: {video_path}")
# print(f"Updated output_srt: {output_srt}")
