#!/usr/bin/env python3
"""Prepare every original Move or Die menu WebM file for LÖVE Android.

The original WebM files are retained in the game archive. Android playback uses
lossless-in-content JPEG frame sequences generated from those exact videos;
SplashMode continues to play the original, separate OGG splash audio.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root")
VIDEO_DIR = ROOT / "Lib/UI/Menu"
FPS = 15
MAX_WIDTH = 640

def run(cmd):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, check=True)

def patch_video_player(path: Path):
    source = path.read_text(encoding="utf-8")
    if "ANDROID_FRAME_SEQUENCE" in source:
        print("Android frame-sequence VideoPlayer patch already present.")
        return

    source = source.replace(
        "function VideoPlayer:closeVideo()\n"
        "  self.video = nil\n"
        "  self.videoFilename = nil\n"
        "  self.atEnd = nil\n"
        "end",
        """function VideoPlayer:closeVideo()
  if self.frameImage then self.frameImage:release() end
  self.video = nil
  self.videoFilename = nil
  self.atEnd = nil
  self.frameImage = nil
  self.frameFiles = nil
  self.frameIndex = nil
  self.frameRate = nil
  self.frameDir = nil
end""",
        1,
    )
    anchor = "function VideoPlayer:openWebm(filename)\n  self:closeVideo()\n"
    replacement = """function VideoPlayer:openWebm(filename)
  self:closeVideo()
  -- ANDROID_FRAME_SEQUENCE: LÖVE Android 11.5 has no love.video.newWebmVideo.
  -- Decode the original WebM into numbered frames during CI; the original
  -- SplashMode still plays its untouched OGG sound on the normal audio path.
  if love._os == "Android" then
    local frameDir = filename:gsub("%.webm$", "") .. ".frames"
    local files = love.filesystem.getDirectoryItems(frameDir)
    local frames = {}
    for i = 1, #files do
      if files[i]:match("^frame_%d+%.jpg$") then
        frames[#frames + 1] = files[i]
      end
    end
    table.sort(frames)
    if #frames == 0 then
      print("[AndroidVideo] No extracted frames found for " .. filename)
      return false
    end
    self.frameFiles = frames
    self.frameDir = frameDir
    self.frameRate = 15
    self.frameIndex = 1
    self.curTime = 0
    self.videoFilename = filename
    self.video = { ANDROID_FRAME_SEQUENCE = true }
    self.frameImage = love.graphics.newImage(frameDir .. "/" .. frames[1])
    self.frameImage:setFilter("linear", "linear")
    if self.sizeToVideo then
      self.width = self.frameImage:getWidth()
      self.height = self.frameImage:getHeight()
    end
    print("[AndroidVideo] Loaded original video frames: " .. #frames .. " from " .. filename)
    return true
  end
"""
    if source.count(anchor) != 1:
        raise SystemExit("Could not uniquely locate VideoPlayer:openWebm")
    source = source.replace(anchor, replacement, 1)

    anchor = "function VideoPlayer:update(dt)\n  if self.video then\n"
    replacement = """function VideoPlayer:update(dt)
  if self.video and self.video.ANDROID_FRAME_SEQUENCE then
    if self.visible and not self.atEnd then
      self.curTime = self.curTime + dt * self.speed
      local nextIndex = math.floor(self.curTime * self.frameRate) + 1
      if nextIndex > #self.frameFiles then
        if self.looping then
          self.curTime = self.curTime % (#self.frameFiles / self.frameRate)
          nextIndex = math.floor(self.curTime * self.frameRate) + 1
        else
          self.atEnd = true
          nextIndex = #self.frameFiles
        end
      end
      if nextIndex ~= self.frameIndex then
        self.frameIndex = nextIndex
        -- Reuse the existing GPU texture instead of allocating a new Image
        -- for every video frame. This keeps decoded video playback bounded
        -- to one frame texture per VideoPlayer on Android.
        local nextFrameData = love.image.newImageData(
          self.frameDir .. "/" .. self.frameFiles[self.frameIndex]
        )
        if self.frameImage then
          self.frameImage:replacePixels(nextFrameData)
        end
        nextFrameData:release()
      end
    end
    return
  end
  if self.video then
"""
    if source.count(anchor) != 1:
        raise SystemExit("Could not uniquely locate VideoPlayer:update")
    source = source.replace(anchor, replacement, 1)

    anchor = "function VideoPlayer:render()\n  if self.visible then\n"
    replacement = """function VideoPlayer:render()
  if self.visible and self.video and self.video.ANDROID_FRAME_SEQUENCE then
    local x, y = fixer:UIToScreen(self.x, self.y)
    local s = fixer:GetScale()
    local w, h = self.width * s, self.height * s
    love.graphics.setColor(self.color)
    love.graphics.setShader()
    love.graphics.draw(self.frameImage, x, y, 0,
      w / self.frameImage:getWidth(), h / self.frameImage:getHeight())
    love.graphics.setColor(255, 255, 255, 255)
    return
  end
  if self.visible then
"""
    if source.count(anchor) != 1:
        raise SystemExit("Could not uniquely locate VideoPlayer:render")
    source = source.replace(anchor, replacement, 1)

    anchor = "function VideoPlayer:renderAt(x, y, w, h)\n  if self.visible then\n"
    replacement = """function VideoPlayer:renderAt(x, y, w, h)
  if self.visible and self.video and self.video.ANDROID_FRAME_SEQUENCE then
    love.graphics.setColor(self.color)
    love.graphics.setShader()
    love.graphics.draw(self.frameImage, x, y, 0,
      w / self.frameImage:getWidth(), h / self.frameImage:getHeight())
    love.graphics.setColor(255, 255, 255, 255)
    return
  end
  if self.visible then
"""
    if source.count(anchor) != 1:
        raise SystemExit("Could not uniquely locate VideoPlayer:renderAt")
    source = source.replace(anchor, replacement, 1)

    path.write_text(source, encoding="utf-8")
    print("Patched VideoPlayer for Android original-frame playback.")

def discover_menu_videos(video_dir: Path):
    """Return every original menu WebM that VideoPlayer may be asked to open."""
    return sorted(
        (path for path in video_dir.rglob("*")
         if path.is_file() and path.suffix.lower() == ".webm"),
        key=lambda path: path.as_posix().lower(),
    )


def prepare_video(src: Path):
    """Extract an Android frame sequence beside one unchanged original WebM."""
    out = src.with_suffix(".frames")
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("frame_*.jpg"):
        old.unlink()
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(src), "-an", "-vf", f"fps={FPS},scale='min({MAX_WIDTH},iw)':-2",
        "-q:v", "2", "-start_number", "1",
        str(out / "frame_%05d.jpg"),
    ])
    count = len(list(out.glob("frame_*.jpg")))
    if count < 2:
        raise SystemExit(f"Frame extraction produced only {count} frames for {src}")
    print(f"{src.name}: extracted {count} frames at {FPS} fps from original WebM.")
    return count


def main():
    if not VIDEO_DIR.is_dir():
        raise SystemExit(f"Original video directory not found: {VIDEO_DIR}")
    videos = discover_menu_videos(VIDEO_DIR)
    if not videos:
        raise SystemExit(f"No original menu WebM videos found under: {VIDEO_DIR}")
    print(f"Preparing all {len(videos)} original menu WebM videos for Android.")
    for src in videos:
        prepare_video(src)
    for audio_name in ("sfx_misc@splash_pub.ogg", "sfx_misc@splash_dev.ogg"):
        audio_path = ROOT / "Lib/Sound/Effects" / audio_name
        if not audio_path.is_file():
            raise SystemExit(f"Required original splash audio is missing: {audio_path}")
        print(f"Preserving original splash audio: {audio_path}")
    patch_video_player(ROOT / "Engine/VideoPlayer.lua")

if __name__ == "__main__":
    main()
