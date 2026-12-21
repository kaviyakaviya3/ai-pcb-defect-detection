"""Contrast and sharpness enhancement (traditional image processing)."""
import cv2
import numpy as np


def clahe(gray, clip_limit=2.0, tile=8):
    return cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile, tile)).apply(gray)


def unsharp_mask(gray, sigma=1.5, amount=0.8):
    blurred = cv2.GaussianBlur(gray, (0, 0), sigma)
    return cv2.addWeighted(gray, 1 + amount, blurred, -amount, 0)


def enhance(gray):
    """CLAHE followed by a mild unsharp mask."""
    return unsharp_mask(clahe(gray))
