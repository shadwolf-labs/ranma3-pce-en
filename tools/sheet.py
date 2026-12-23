"""Contact sheet: sheet.py out.png cols img1 img2 ... (2x nearest upscale off; labels with file index)."""
import sys
from PIL import Image, ImageDraw
out, cols, files = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ims = [Image.open(f).convert('RGB') for f in files]
w = max(i.size[0] for i in ims); h = max(i.size[1] for i in ims)
rows = (len(ims) + cols - 1) // cols
s = Image.new('RGB', (w * cols, h * rows), (40, 40, 40)); d = ImageDraw.Draw(s)
for k, im in enumerate(ims):
    x, y = (k % cols) * w, (k // cols) * h; s.paste(im, (x, y)); d.text((x + 3, y + 3), str(k), fill=(255, 0, 255))
s.save(out)
