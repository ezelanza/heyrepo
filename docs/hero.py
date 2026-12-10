"""README image -> docs/hero.png (1600x800): a repo's skills -> the bot -> a chat with a Run button."""
import os
from PIL import Image, ImageDraw, ImageFont
OUT = os.path.dirname(os.path.abspath(__file__))
W, H = 1600, 800
BG = "#0E141B"; WHITE = "#FFFFFF"; ACC = "#8AB4F8"; RED = "#F28B82"; GREY = "#9AA4B2"
CARD = "#161F2A"; LINE = "#2A3646"; GREEN = "#6DD58C"; SOFT = "#D6DEE8"
HN = "/System/Library/Fonts/HelveticaNeue.ttc"
MONO = os.path.expanduser("~/Library/Fonts/JetBrainsMonoNerdFont-Regular.ttf")
MONOB = os.path.expanduser("~/Library/Fonts/JetBrainsMonoNerdFont-Bold.ttf")
def f(s, b=True): return ImageFont.truetype(HN, s, index=1 if b else 0)
def m(s, b=False): return ImageFont.truetype(MONOB if b else MONO, s)
im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)

def arrow(x1, x2, y):
    d.line([x1, y, x2 - 18, y], fill=ACC, width=5)
    d.polygon([(x2 - 22, y - 14), (x2, y), (x2 - 22, y + 14)], fill=ACC)

# 1. the repo
d.text((80, 70), "your repo", font=m(26), fill=GREY)
d.rounded_rectangle([80, 120, 470, 560], radius=24, fill=CARD, outline=LINE, width=3)
d.text((115, 150), "owner/repo", font=m(32, True), fill=WHITE)
y = 225
for t, c in [("AGENTS.md", SOFT), (".agents/skills/", GREEN), ("  install/SKILL.md", SOFT),
             ("  upgrade/SKILL.md", SOFT), ("  fix/SKILL.md", SOFT), ("README.md", GREY)]:
    d.text((115, y), t, font=m(28, c == GREEN), fill=c); y += 52
arrow(490, 600, 340)

# 2. the bot (an original little robot: rounded head, antenna, two eyes)
cx, cy = 740, 340
d.line([cx, cy - 150, cx, cy - 110], fill=ACC, width=6); d.ellipse([cx - 14, cy - 172, cx + 14, cy - 144], fill=RED)
d.rounded_rectangle([cx - 115, cy - 110, cx + 115, cy + 70], radius=44, fill="#1E2A3A", outline=ACC, width=5)
for ex in (cx - 48, cx + 48):
    d.ellipse([ex - 22, cy - 45, ex + 22, cy - 1], fill=ACC)
d.rounded_rectangle([cx - 50, cy + 22, cx + 50, cy + 36], radius=7, fill=SOFT)
d.text((cx, cy + 120), "reads the skills", font=f(28, False), fill=GREY, anchor="mm")
arrow(880, 990, 340)

# 3. the chat
x0, x1 = 1010, 1520
d.text((x0, 70), "your team's chat", font=m(26), fill=GREY)
d.rounded_rectangle([x0, 120, x1, 680], radius=24, fill=CARD, outline=LINE, width=3)
d.rounded_rectangle([x0 + 110, 150, x1 - 30, 222], radius=30, fill="#2B5CD6")
d.text((x0 + 140, 186), "how do I install this?", font=f(32, False), fill=WHITE, anchor="lm")
d.text((x0 + 30, 260), "Following install:", font=f(30), fill=SOFT)
d.rounded_rectangle([x0 + 30, 310, x1 - 30, 380], radius=12, fill=BG, outline=LINE, width=2)
d.text((x0 + 55, 345), "docker compose up -d", font=m(30), fill=WHITE, anchor="lm")
d.rounded_rectangle([x0 + 30, 410, x0 + 170, 470], radius=12, fill="#1F7A45")
d.text((x0 + 100, 440), "Run", font=f(30), fill=WHITE, anchor="mm")
d.rounded_rectangle([x0 + 190, 410, x0 + 350, 470], radius=12, outline=GREY, width=2)
d.text((x0 + 270, 440), "Cancel", font=f(30, False), fill=SOFT, anchor="mm")
d.text((x0 + 30, 515), "nothing runs until", font=f(28, False), fill=GREY)
d.text((x0 + 30, 553), "someone taps Run", font=f(28, False), fill=GREY)

d.text((W // 2, 745), "You have a repo. Now it has a Slack bot.", font=f(40), fill=WHITE, anchor="mm")
im.save(os.path.join(OUT, "hero.png")); print("ok")
