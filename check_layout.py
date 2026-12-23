"""Offline comparison only; never sends device input."""
import sys
from pathlib import Path
from PIL import Image, ImageChops, ImageStat

REFERENCE = Path(__file__).parent / 'demo' / 'result.png'
KEYPAD = (0, 275, 360, 620)


def matches(image):
    with Image.open(REFERENCE) as ref:
        if image.size != ref.size:
            return False
        diff = ImageChops.difference(image.crop(KEYPAD).convert('RGB'),
                                     ref.crop(KEYPAD).convert('RGB'))
        return max(ImageStat.Stat(diff).mean) < 12


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 check_layout.py IMAGE')
    with Image.open(sys.argv[1]) as frame:
        if not matches(frame):
            sys.exit('MISMATCH')
        print('MATCH')
