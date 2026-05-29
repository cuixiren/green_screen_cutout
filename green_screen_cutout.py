from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Remove a green-screen background and export a transparent PNG."
    )
    parser.add_argument("input", type=Path, help="Path to the green-screen image.")
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Output PNG path. Defaults to '<input_stem>_cutout.png' next to the input file.",
    )
    parser.add_argument(
        "--green-mode",
        choices=("soft", "strict"),
        default="soft",
        help="Use 'strict' for bright flat chroma green, or 'soft' for softer green edges.",
    )
    parser.add_argument(
        "--target-size",
        type=int,
        default=None,
        help="Fit the result onto an NxN transparent canvas. Omit to keep cropped size.",
    )
    parser.add_argument(
        "--padding",
        type=int,
        default=8,
        help="Transparent padding inside the target canvas when --target-size is used.",
    )
    parser.add_argument(
        "--crop-padding",
        type=int,
        default=4,
        help="Extra pixels to keep around the detected foreground.",
    )
    parser.add_argument(
        "--alpha-threshold",
        type=int,
        default=8,
        help="Minimum alpha value treated as foreground when cropping.",
    )
    parser.add_argument(
        "--no-despill",
        action="store_true",
        help="Disable green-edge despill cleanup.",
    )
    return parser.parse_args()


def default_output_path(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}_cutout.png")


def green_candidate(rgb: np.ndarray, mode: str) -> np.ndarray:
    r = rgb[..., 0].astype(np.int16)
    g = rgb[..., 1].astype(np.int16)
    b = rgb[..., 2].astype(np.int16)
    if mode == "strict":
        return (g > 140) & (g > r * 1.35 + 35) & (g > b * 1.35 + 35)
    return (g > 90) & (g > r * 1.14 + 14) & (g > b * 1.14 + 14)


def connected_bg_mask(rgba: np.ndarray, mode: str) -> np.ndarray:
    cand = green_candidate(rgba[..., :3], mode)
    height, width = cand.shape
    bg = np.zeros_like(cand, dtype=bool)
    q: deque[tuple[int, int]] = deque()

    for x in range(width):
        for y in (0, height - 1):
            if cand[y, x] and not bg[y, x]:
                bg[y, x] = True
                q.append((y, x))
    for y in range(height):
        for x in (0, width - 1):
            if cand[y, x] and not bg[y, x]:
                bg[y, x] = True
                q.append((y, x))

    while q:
        y, x = q.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < height and 0 <= nx < width and cand[ny, nx] and not bg[ny, nx]:
                bg[ny, nx] = True
                q.append((ny, nx))

    return bg


def remove_background(image: Image.Image, green_mode: str, despill: bool) -> Image.Image:
    rgba = np.array(image.convert("RGBA"))
    bg = connected_bg_mask(rgba, green_mode)
    bg_expanded = np.array(
        Image.fromarray((bg.astype(np.uint8) * 255), "L").filter(ImageFilter.MaxFilter(3))
    ) > 0

    rgb = rgba[..., :3]
    r = rgb[..., 0].astype(np.int16)
    g = rgb[..., 1].astype(np.int16)
    b = rgb[..., 2].astype(np.int16)

    extra_green = (g > 112) & (g > r * 1.05 + 8) & (g > b * 1.05 + 8)
    remove = bg | (bg_expanded & extra_green)
    rgba[..., 3] = np.where(remove, 0, rgba[..., 3])

    if despill:
        alpha = rgba[..., 3]
        edge_zone = np.array(
            Image.fromarray((remove.astype(np.uint8) * 255), "L").filter(ImageFilter.MaxFilter(5))
        ) > 0
        spill = edge_zone & (alpha > 0) & (g > 105) & (g > r * 1.02 + 5) & (g > b * 1.02 + 5)
        rgba[..., 1] = np.where(
            spill,
            np.minimum(rgba[..., 1], np.maximum(rgba[..., 0], rgba[..., 2]) + 20),
            rgba[..., 1],
        )
        rgba[..., 3] = np.where(spill, np.minimum(alpha, 120), alpha)

    return Image.fromarray(rgba, "RGBA")


def alpha_bbox(image: Image.Image, alpha_threshold: int) -> tuple[int, int, int, int]:
    rgba = np.array(image.convert("RGBA"))
    alpha = rgba[..., 3]
    ys, xs = np.where(alpha > alpha_threshold)
    if len(xs) == 0:
        raise RuntimeError("No foreground pixels detected after green-screen removal.")
    return int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)


def crop_foreground(image: Image.Image, crop_padding: int, alpha_threshold: int) -> Image.Image:
    x0, y0, x1, y1 = alpha_bbox(image, alpha_threshold)
    x0 = max(0, x0 - crop_padding)
    y0 = max(0, y0 - crop_padding)
    x1 = min(image.width, x1 + crop_padding)
    y1 = min(image.height, y1 + crop_padding)
    return image.crop((x0, y0, x1, y1))


def fit_to_canvas(image: Image.Image, target_size: int | None, padding: int) -> Image.Image:
    if target_size is None:
        return image
    if target_size <= padding * 2:
        raise ValueError("--target-size must be larger than twice --padding.")

    max_w = target_size - padding * 2
    max_h = target_size - padding * 2
    scale = min(max_w / image.width, max_h / image.height)
    new_size = (
        max(1, int(round(image.width * scale))),
        max(1, int(round(image.height * scale))),
    )
    resized = image.resize(new_size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
    canvas.paste(resized, ((target_size - new_size[0]) // 2, (target_size - new_size[1]) // 2), resized)
    return canvas


def cutout_image(
    image: Image.Image,
    green_mode: str,
    target_size: int | None,
    padding: int,
    crop_padding: int,
    alpha_threshold: int,
    despill: bool,
) -> Image.Image:
    transparent = remove_background(image, green_mode, despill)
    cropped = crop_foreground(transparent, crop_padding, alpha_threshold)
    return fit_to_canvas(cropped, target_size, padding)


def main() -> None:
    args = parse_args()
    input_path = args.input
    output_path = args.output or default_output_path(input_path)

    image = Image.open(input_path).convert("RGBA")
    result = cutout_image(
        image=image,
        green_mode=args.green_mode,
        target_size=args.target_size,
        padding=args.padding,
        crop_padding=args.crop_padding,
        alpha_threshold=args.alpha_threshold,
        despill=not args.no_despill,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.save(output_path)
    print(output_path)


if __name__ == "__main__":
    main()
