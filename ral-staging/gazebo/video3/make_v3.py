"""Anonymous review video: reuses the recorded video, replaces title/close cards with anonymous ones and the old
concurrent-Nav2 slide with the final results (service points, AMCL/lidar, pedestrians, real building)."""
import subprocess, os
from PIL import Image, ImageDraw, ImageFont
SRC = "/home/claude/hub-placement/ral-staging/video/RAL_video_leakage_aware_staging.mp4"
W, H, FPS = 1280, 720, 30
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"; FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
font = lambda s, b=False: ImageFont.truetype(FB if b else F, s)
INK, INK2, BG = (31, 31, 30), (92, 91, 85), (247, 247, 245)
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS)]

def still(im, secs, name):
    im.save(f"{name}.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", f"{name}.png", "-t", str(secs), *ENC, f"{name}.mp4"], check=True)

def cut(a, b, name):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(a), "-to", str(b), "-i", SRC, *ENC, "-an", f"{name}.mp4"], check=True)

im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
d.text((80, 200), "When Should Robots Hide Where They Wait?", font=font(46, True), fill=INK)
d.text((80, 270), "Leakage-Aware Randomized Staging for Capacity-Constrained Multi-Robot Response", font=font(26), fill=INK2)
d.text((80, 360), "Anonymous authors (double-anonymous review)", font=font(24), fill=INK)
d.text((80, 400), "Supplementary video, IEEE Robotics and Automation Letters submission", font=font(20), fill=INK2)
still(im, 4, "s0_title")
cut(4.0, 67.2, "s1_main")
cut(77.2, 83.7, "s2_travel")

im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
d.text((24, 12), "Concurrent Nav2 robots: verify reachability first", font=font(26, True), fill=INK)
d.text((24, 48), "Every dispatch the policy can produce, three Nav2 robots in Gazebo, 15 layouts. Model reachability: under half the planned", font=font(17), fill=INK2)
d.text((24, 72), "gain realized. Slack-verified arcs + interference-aware service points: planned value realized exactly in 14 of 15 layouts.", font=font(17), fill=INK2)
fig = Image.open("/home/claude/ral/fig_nav2_layouts.png").convert("RGB"); fig.thumbnail((1180, 590), Image.LANCZOS)
im.paste(fig, ((W - fig.width) // 2, 112)); still(im, 11, "s3_nav2")

im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
d.text((24, 12), "Realistic sensing and a real building", font=font(26, True), fill=INK)
L = [("Lidar + AMCL, drifting odometry, 6 pedestrians", True),
     ("Goal error 0.40 m on average; 14 of 15 layouts still realize exactly the planned value.", False),
     ("One arc failed: localization error closed a 1 m gap. Calibrate slack with the deployed localization.", False), ("", False),
     ("Camera-based leakage", True),
     ("Optimizing against where cameras can see beats a single leakage estimate (10.4% vs 8.7% gain, 2 cameras).", False), ("", False),
     ("Real building (Willow Garage map)", True),
     ("Synthetic slack did not transfer: 5 of 13 legs on time through 0.9 m doorways.", False),
     ("Per-building Nav2 calibration: all legs on time, planned = realized, but the gain shrinks to 1.3%.", False)]
y = 110
for t, b in L:
    d.text((60, y), t, font=font(24 if b else 21, b), fill=INK if b else INK2); y += 40 if t else 22
still(im, 12, "s4_real")

im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
y = 210
for t, b in [("Randomize robot staging only when", True), ("  - zones need all their alarms served, by reliable robots,", False),
             ("  - reachability is sparse and capacity tight,", False), ("  - the chance the staging leaks is below q*, and", False),
             ("  - reachability has been verified with the deployed navigation and localization.", False), ("", False),
             ("Code and data: anonymous.4open.science/r/leakage-aware-staging-ral", False)]:
    d.text((80, y), t, font=font(28, b), fill=INK); y += 42
still(im, 7, "s5_close")

with open("list.txt", "w") as f:
    for n in ("s0_title", "s1_main", "s2_travel", "s3_nav2", "s4_real", "s5_close"): f.write(f"file '{os.getcwd()}/{n}.mp4'\n")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "-movflags", "+faststart", "video_anonymous.mp4"], check=True)
print(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "video_anonymous.mp4"], capture_output=True, text=True).stdout)
