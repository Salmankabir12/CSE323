"""Generate reusable real photos for the two scheduling experiments."""
from pathlib import Path
import random
import shutil
from PIL import Image, ImageDraw


def prepare_demo(root):
    root = Path(root)
    normal, urgent = root / 'normal', root / 'urgent'
    normal.mkdir(parents=True, exist_ok=True)
    urgent.mkdir(parents=True, exist_ok=True)
    randomizer = random.Random(323)
    for index in range(32):
        path = normal / f'photo-{index:02d}.jpg'
        if not path.exists():
            # Deterministic patterned photos provide real decode/resize work.
            image = Image.new('RGB', (2560, 1600), (28, 45, 65))
            draw = ImageDraw.Draw(image)
            for _ in range(1800):
                x, y = randomizer.randrange(2560), randomizer.randrange(1600)
                color = tuple(randomizer.randrange(256) for _ in range(3))
                draw.rectangle((x, y, x + 80, y + 80), fill=color)
            image.save(path, quality=92)
    target = urgent / 'thumbnail.jpg'
    if not target.exists():
        shutil.copyfile(normal / 'photo-00.jpg', target)
    return normal, urgent
