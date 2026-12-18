"""Create the deterministic test images in ``tests/data``.

The PNG files are committed. This script documents how they were made and is
only needed again if the image set itself is to change (which also means a new
``reference.json``; see ``tests/README.md``).
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "data"


def pink_noise(height, width, rng, alpha=1.0):
    """1/f^alpha noise, scaled to [0, 1]."""
    fy = np.fft.fftfreq(height)[:, None]
    fx = np.fft.fftfreq(width)[None, :]
    f = np.sqrt(fx**2 + fy**2)
    f[0, 0] = 1.0
    spec = (rng.standard_normal((height, width)) + 1j * rng.standard_normal((height, width))) / f**alpha
    x = np.real(np.fft.ifft2(spec))
    return (x - x.min()) / (x.max() - x.min())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261218)

    # 1) natural-image-like colour noise, landscape
    img = np.stack([pink_noise(300, 400, rng) for _ in range(3)], -1)
    Image.fromarray((img * 255).astype(np.uint8)).save(OUT / "pink_color_400x300.png")

    # 2) geometric shapes, true greyscale file (mode "L"), square
    im = Image.new("L", (512, 512), 40)
    d = ImageDraw.Draw(im)
    d.rectangle([60, 80, 250, 300], fill=200)
    d.ellipse([280, 120, 470, 330], fill=120)
    d.polygon([(100, 460), (256, 340), (420, 470)], fill=240)
    d.line([(0, 0), (511, 380)], fill=255, width=5)
    for k in range(12):
        d.rectangle([20 + 40 * k, 20, 40 + 40 * k, 50], fill=60 + 15 * k)
    Image.fromarray(np.asarray(im)).save(OUT / "shapes_gray_512x512.png")

    # 3) smooth colour gradients plus bars, wide, asymmetric
    yy, xx = np.mgrid[0:360, 0:640]
    r = 255 * xx / 639
    g = 255 * yy / 359
    b = 127.5 * (1 + np.sin(xx / 17.0) * np.cos(yy / 29.0))
    img = np.stack([r, g, b], -1)
    img[40:120, 400:620] = [250, 30, 30]
    img[200:340, 30:90] = [20, 220, 240]
    Image.fromarray(img.astype(np.uint8)).save(OUT / "gradient_bars_640x360.png")

    # 4) tiny image with odd side lengths (exercises every upscaling path)
    img = np.stack([pink_noise(61, 97, rng, alpha=0.7) for _ in range(3)], -1)
    Image.fromarray((img * 255).astype(np.uint8)).save(OUT / "tiny_color_97x61.png")

    # 5) portrait format, steeper spectrum, mixed with a texture
    base = np.stack([pink_noise(520, 240, rng, alpha=1.4) for _ in range(3)], -1)
    yy, xx = np.mgrid[0:520, 0:240]
    tex = 0.5 + 0.5 * np.sign(np.sin(xx / 6.0 + yy / 9.0))
    img = 0.75 * base + 0.25 * tex[..., None]
    Image.fromarray((img * 255).astype(np.uint8)).save(OUT / "portrait_texture_240x520.png")


if __name__ == "__main__":
    main()
