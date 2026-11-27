#!/usr/bin/env sh
# Turn the Playwright recording (scripts/_video/*.webm) into docs/screenshots/demo.gif with ffmpeg.
# 2-pass palette for good colours; 900px wide, 8 fps keeps it under 5 MB.
set -e
cd "$(dirname "$0")/.."
IN=$(ls scripts/_video/*.webm | head -1)
FILTERS="fps=8,scale=900:-1:flags=lanczos"
ffmpeg -y -v error -t 20 -i "$IN" -vf "$FILTERS,palettegen=max_colors=128" scripts/_video/palette.png
ffmpeg -y -v error -t 20 -i "$IN" -i scripts/_video/palette.png \
  -lavfi "$FILTERS [x]; [x][1:v] paletteuse=dither=bayer:bayer_scale=4" docs/screenshots/demo.gif
ls -la docs/screenshots/demo.gif
