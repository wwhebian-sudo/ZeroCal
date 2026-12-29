"""Fast framebuffer writer (320x170 RGB565) for /dev/fb0."""

from __future__ import annotations

import os

import numpy as np
from PIL import Image

FB_WIDTH = 320
FB_HEIGHT = 170


class Framebuffer:
    def __init__(self, path: str = "/dev/fb0") -> None:
        self.path = path
        self._fd = os.open(path, os.O_RDWR)

    def blit(self, img: Image.Image) -> None:
        if img.mode != "RGB":
            img = img.convert("RGB")
        if img.size != (FB_WIDTH, FB_HEIGHT):
            img = img.resize((FB_WIDTH, FB_HEIGHT), Image.Resampling.BILINEAR)
        arr = np.asarray(img, dtype=np.uint16)
        r = (arr[:, :, 0] >> 3) << 11
        g = (arr[:, :, 1] >> 2) << 5
        b = arr[:, :, 2] >> 3
        rgb565 = (r | g | b).astype("<u2")
        os.lseek(self._fd, 0, os.SEEK_SET)
        os.write(self._fd, rgb565.tobytes())

    def close(self) -> None:
        try:
            os.close(self._fd)
        except Exception:
            pass
