#!/usr/bin/env python3
"""
Image utilities for V9 judgment system.

Provides utilities for image encoding, conversion, and visualization saving.
"""

import base64
from pathlib import Path
from typing import Optional


def image_to_base64(image_path: str) -> Optional[str]:
    """
    Convert image file to base64 string for embedding in HTML.

    Args:
        image_path: Path to the image file

    Returns:
        Base64-encoded string, or None if the file cannot be read

    Example:
        >>> b64 = image_to_base64('/path/to/image.jpg')
        >>> html = f'<img src="data:image/jpeg;base64,{b64}" />'
    """
    try:
        image_path_obj = Path(image_path)
        if not image_path_obj.exists():
            print(f"Warning: Image file not found: {image_path}")
            return None

        with open(image_path, 'rb') as f:
            img_bytes = f.read()
            return base64.b64encode(img_bytes).decode('utf-8')

    except Exception as e:
        print(f"Warning: Failed to read image {image_path}: {e}")
        return None


def save_base64_image(base64_str: str, output_path: str) -> bool:
    """
    Save a base64-encoded image string to a file.

    Args:
        base64_str: Base64-encoded image data
        output_path: Output file path

    Returns:
        True if successful, False otherwise

    Example:
        >>> save_base64_image(b64_data, '/tmp/output.png')
    """
    try:
        img_bytes = base64.b64decode(base64_str)
        output_path_obj = Path(output_path)
        output_path_obj.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'wb') as f:
            f.write(img_bytes)

        return True

    except Exception as e:
        print(f"Error: Failed to save image to {output_path}: {e}")
        return False


def get_image_mime_type(image_path: str) -> str:
    """
    Determine MIME type from image file extension.

    Args:
        image_path: Path to the image file

    Returns:
        MIME type string (e.g., 'image/jpeg', 'image/png')

    Example:
        >>> mime = get_image_mime_type('photo.jpg')
        >>> # Returns 'image/jpeg'
    """
    ext = Path(image_path).suffix.lower()

    mime_types = {
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.gif': 'image/gif',
        '.bmp': 'image/bmp',
        '.webp': 'image/webp',
        '.svg': 'image/svg+xml',
    }

    return mime_types.get(ext, 'image/jpeg')


def image_to_data_uri(image_path: str) -> Optional[str]:
    """
    Convert image to a complete data URI for HTML embedding.

    Args:
        image_path: Path to the image file

    Returns:
        Complete data URI string (e.g., 'data:image/jpeg;base64,...'),
        or None if conversion fails

    Example:
        >>> uri = image_to_data_uri('/path/to/image.jpg')
        >>> html = f'<img src="{uri}" />'
    """
    b64 = image_to_base64(image_path)
    if b64 is None:
        return None

    mime_type = get_image_mime_type(image_path)
    return f"data:{mime_type};base64,{b64}"
