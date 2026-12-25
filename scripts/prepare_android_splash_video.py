#!/usr/bin/env python3
"""Prepare original Move or Die menu videos without reducing visual fidelity.

The original WebM files remain unchanged in the game archive. On Android,
LÖVE 11.5 uses lossless PNG frame sequences extracted at the source video's
native resolution and original frame timestamps. One GPU texture is reused
by VideoPlayer while frames are replaced, avoiding per-frame texture growth.
"""
from pathlib import Path
import json
import subprocess
import sys
from fractions import Fraction

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root")
VIDEO_DIR = ROOT / "Lib/UI/Menu"


def run(cmd):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, check=True)


def parse_rate(value):
    try:
        rate = float(Fraction(str(value)))
        return rate if rate > 0 else 0.0
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe_video(src: Path):
    """Read source dimensions and exact presentation timestamps for every frame."""
    command = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_streams", "-show_frames",
        "-show_entries",
        "stream=width,height,avg_frame_rate,r_frame_rate:"
        "frame=best_effort_timestamp_time,pkt_duration_time",
        "-of", "json", str(src),
    ]
    result = subprocess.run(
        command, check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    report = json.loads(result.stdout)
    streams = report.get("streams") or []
    frames = report.get("frames") or []
    if not streams or not frames:
        raise SystemExit(f"ffprobe found no usable video stream/frames: {src}")

    stream = streams[0]
    width = int(stream.get("width") or 0)
    height = int(stream.get("height") or 0)
    frame_rate = parse_rate(stream.get("avg_frame_rate")) or parse_rate(
        stream.get("r_frame_rate")
    )
    if width <= 0 or height <= 0:
        raise SystemExit(f"Invalid source video dimensions for {src}: {width}x{height}")
    if frame_rate <= 0:
        raise SystemExit(f"Could not determine source frame rate for {src}")

    timestamps = []
    packet_durations = []
    for index, frame in enumerate(frames):
        try:
            timestamp = float(frame["best_effort_timestamp_time"])
        except (KeyError, TypeError, ValueError):
            timestamp = index / frame_rate
        try:
            packet_duration = float(frame.get("pkt_duration_time") or 0)
        except (TypeError, ValueError):
            packet_duration = 0.0
        timestamps.append(timestamp)
        packet_durations.append(packet_duration)

    first_timestamp = timestamps[0]
    timestamps = [max(0.0, value - first_timestamp) for value in timestamps]

    # Retain source frame boundaries. If the container omits a packet duration,
    # derive it from the next presentation timestamp; only the last frame needs
    # the source frame-rate fallback.
    fallback_duration = 1.0 / frame_rate
    durations = []
    for index, packet_duration in enumerate(packet_durations):
        if packet_duration > 0:
            duration = packet_duration
        elif index + 1 < len(timestamps) and timestamps[index + 1] > timestamps[index]:
            duration = timestamps[index + 1] - timestamps[index]
        elif index > 0 and timestamps[index] > timestamps[index - 1]:
            duration = timestamps[index] - timestamps[index - 1]
        else:
            duration = fallback_duration
        durations.append(duration)

    # Guard against tiny timestamp rounding differences and malformed metadata.
    for index in range(1, len(timestamps)):
        timestamps[index] = max(timestamps[index], timestamps[index - 1])

    return {
        "width": width,
        "height": height,
        "frame_rate": frame_rate,
        "timestamps": timestamps,
        "durations": durations,
    }


def patch_video_player(path: Path):
    source = path.read_text(encoding="utf-8")
    if "ANDROID_FRAME_SEQUENCE_NATIVE_PNG" in source:
        print("Full-fidelity Android frame-sequence VideoPlayer patch already present.")
        return

    old_close = (
        "function VideoPlayer:closeVideo()\n"
        "  self.video = nil\n"
        "  self.videoFilename = nil\n"
        "  self.atEnd = nil\n"
        "end"
    )
    new_close = """function VideoPlayer:closeVideo()
  if self.frameImage then self.frameImage:release() end
  self.video = nil
  self.videoFilename = nil
  self.atEnd = nil
  self.frameImage = nil
  self.frameFiles = nil
  self.frameIndex = nil
  self.frameTimestamps = nil
  self.frameDurations = nil
  self.frameSequenceDuration = nil
  self.frameDir = nil
end"""
    if source.count(old_close) != 1:
        raise SystemExit("Could not uniquely locate VideoPlayer:closeVideo")
    source = source.replace(old_close, new_close, 1)

    anchor = "function VideoPlayer:openWebm(filename)\n  self:closeVideo()\n"
    replacement = """function VideoPlayer:openWebm(filename)
  self:closeVideo()
  -- ANDROID_FRAME_SEQUENCE_NATIVE_PNG: preserve every decoded source frame.
  -- CI extracts lossless PNGs at native dimensions and records source PTS values.
  if love._os == "Android" then
    local frameDir = filename:gsub("%.webm$", "") .. ".frames"
    local files = love.filesystem.getDirectoryItems(frameDir)
    local frames = {}
    for i = 1, #files do
      if files[i]:match("^frame_%d+%.png$") then
        frames[#frames + 1] = files[i]
      end
    end
    table.sort(frames)
    if #frames == 0 then
      print("[AndroidVideo] No native PNG frames found for " .. filename)
      return false
    end

    local timingData = love.filesystem.read(frameDir .. "/timestamps.txt")
    if not timingData then
      print("[AndroidVideo] Missing source frame timestamps for " .. filename)
      return false
    end
    local frameTimestamps, frameDurations = {}, {}
    for timestamp, duration in timingData:gmatch("([%d%.]+),([%d%.]+)") do
      frameTimestamps[#frameTimestamps + 1] = tonumber(timestamp)
      frameDurations[#frameDurations + 1] = tonumber(duration)
    end
    if #frameTimestamps ~= #frames or #frameDurations ~= #frames then
      print("[AndroidVideo] Frame/timestamp count mismatch for " .. filename
        .. "; frames=" .. tostring(#frames)
        .. "; timestamps=" .. tostring(#frameTimestamps))
      return false
    end

    self.frameFiles = frames
    self.frameDir = frameDir
    self.frameTimestamps = frameTimestamps
    self.frameDurations = frameDurations
    self.frameSequenceDuration = frameTimestamps[#frames] + frameDurations[#frames]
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
    print("[AndroidVideo] Loaded full-fidelity original frames: " .. #frames
      .. " at " .. tostring(self.frameImage:getWidth()) .. "x"
      .. tostring(self.frameImage:getHeight()) .. " from " .. filename)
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
      local sequenceDuration = self.frameSequenceDuration or 0
      if sequenceDuration > 0 then
        if self.looping and self.curTime >= sequenceDuration then
          self.curTime = self.curTime % sequenceDuration
          self.frameIndex = 1
        elseif not self.looping and self.curTime >= sequenceDuration then
          self.curTime = sequenceDuration
          self.atEnd = true
        end
      end

      local nextIndex = self.frameIndex or 1
      if self.curTime < (self.frameTimestamps[nextIndex] or 0) then
        nextIndex = 1
      end
      while nextIndex < #self.frameFiles
        and self.frameTimestamps[nextIndex + 1] <= self.curTime do
        nextIndex = nextIndex + 1
      end
      if self.atEnd then nextIndex = #self.frameFiles end

      if nextIndex ~= self.frameIndex then
        self.frameIndex = nextIndex
        -- Reuse one GPU texture; decode/release only the current PNG frame.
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
    -- Temporary renderer isolation probe: draw in the same VideoPlayer pass
    -- and inspect the decoded source pixel once. Remove after black-screen cause is isolated.
    if not self._androidVideoPassProbeLogged then
      self._androidVideoPassProbeLogged = true
      local ok, pixelReport = pcall(function()
        local data = self.frameImage:getData()
        local r, g, b, a = data:getPixel(
          math.floor(data:getWidth() / 2), math.floor(data:getHeight() / 2))
        data:release()
        return string.format("centerPixel=%.3f,%.3f,%.3f,%.3f", r, g, b, a)
      end)
      print("[AndroidVideo] render-pass-probe; " .. tostring(ok and pixelReport or pixelReport))
      love.graphics.setShader()
      love.graphics.setColor(0, 1, 1, 1)
      love.graphics.rectangle("fill", x + 12, y + 12, 64, 64)
      love.graphics.setColor(255, 255, 255, 255)
      print("[AndroidVideo] same-pass cyan marker drawn")
    end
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
    print("Patched VideoPlayer for full-fidelity original-frame playback.")


def discover_menu_videos(video_dir: Path):
    """Return every original menu WebM that VideoPlayer may be asked to open."""
    return sorted(
        (path for path in video_dir.rglob("*")
         if path.is_file() and path.suffix.lower() == ".webm"),
        key=lambda path: path.as_posix().lower(),
    )


def prepare_video(src: Path):
    """Extract every decoded frame losslessly, at the original dimensions and PTS."""
    metadata = probe_video(src)
    out = src.with_suffix(".frames")
    out.mkdir(parents=True, exist_ok=True)
    for pattern in ("frame_*.jpg", "frame_*.png"):
        for old in out.glob(pattern):
            old.unlink()

    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(src), "-map", "0:v:0", "-an", "-vsync", "0",
        "-frames:v", str(len(metadata["timestamps"])),
        "-start_number", "1", "-c:v", "png", "-compression_level", "9",
        str(out / "frame_%05d.png"),
    ])

    frame_paths = sorted(out.glob("frame_*.png"))
    if len(frame_paths) != len(metadata["timestamps"]):
        raise SystemExit(
            f"Full-fidelity extraction count mismatch for {src}: "
            f"ffprobe={len(metadata['timestamps'])}; ffmpeg={len(frame_paths)}"
        )
    if len(frame_paths) < 2:
        raise SystemExit(f"Frame extraction produced only {len(frame_paths)} frames for {src}")

    manifest = out / "timestamps.txt"
    with manifest.open("w", encoding="utf-8", newline="\n") as handle:
        for timestamp, duration in zip(metadata["timestamps"], metadata["durations"]):
            handle.write(f"{timestamp:.9f},{duration:.9f}\n")

    print(
        f"{src.name}: preserved {len(frame_paths)} source frames at "
        f"{metadata['width']}x{metadata['height']}, "
        f"{metadata['frame_rate']:.6f} average fps; lossless PNG."
    )
    return len(frame_paths)


def main():
    if not VIDEO_DIR.is_dir():
        raise SystemExit(f"Original video directory not found: {VIDEO_DIR}")
    videos = discover_menu_videos(VIDEO_DIR)
    if not videos:
        raise SystemExit(f"No original menu WebM videos found under: {VIDEO_DIR}")
    print(f"Preparing all {len(videos)} original menu WebM videos at full visual fidelity.")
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
