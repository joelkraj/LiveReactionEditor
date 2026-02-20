"""
Generate shorts_ui_template.png for template matching.

This creates a sample template image that can be used as a starting point.
For best results, capture the actual Like/Comment/Share buttons from your
YouTube Shorts recordings at a consistent resolution.

Usage:
    python generate_template.py

Output:
    assets/shorts_ui_template.png
"""

import cv2
import numpy as np
from pathlib import Path


def create_shorts_template(output_path: str, width: int = 60, height: int = 200):
    """
    Create a template image for YouTube Shorts UI buttons.
    
    The template includes:
    - Like button (thumbs up icon)
    - Comment button (speech bubble)
    - Share button (share arrow)
    
    Args:
        output_path: Where to save the template
        width: Template width in pixels (default: 60)
        height: Template height in pixels (default: 200)
    """
    # Create white background
    template = np.ones((height, width, 3), dtype=np.uint8) * 240
    
    # Button positions (vertically stacked)
    button_spacing = height // 4
    center_x = width // 2
    
    # Like button (thumbs up) - top position
    like_y = button_spacing // 2
    
    # Draw thumbs up icon
    # Thumb (circle at top)
    cv2.circle(template, (center_x, like_y - 10), 12, (100, 100, 100), 2)
    # Thumb base (rectangle)
    cv2.rectangle(template, 
                  (center_x - 10, like_y), 
                  (center_x + 10, like_y + 20), 
                  (100, 100, 100), 2)
    
    # Comment button (speech bubble) - middle position  
    comment_y = button_spacing + button_spacing // 2
    
    # Draw speech bubble
    # Main circle
    cv2.circle(template, (center_x, comment_y - 5), 15, (100, 100, 100), 2)
    # Bubble tail
    pts = np.array([
        [center_x - 5, comment_y + 8],
        [center_x + 5, comment_y + 8],
        [center_x, comment_y + 15]
    ], dtype=np.int32)
    cv2.fillPoly(template, [pts], (100, 100, 100))
    
    # Share button (arrow) - bottom position
    share_y = 2 * button_spacing + button_spacing // 2
    
    # Draw share arrow (three dots connected)
    dot_radius = 5
    dot_spacing = 12
    # Three horizontal dots
    for i in range(3):
        dot_x = center_x - dot_spacing + i * dot_spacing
        cv2.circle(template, (dot_x, share_y), dot_radius, (100, 100, 100), -1)
    
    # Add subtle border
    cv2.rectangle(template, (0, 0), (width - 1, height - 1), (200, 200, 200), 1)
    
    # Add slight noise for realism
    noise = np.random.normal(0, 3, template.shape).astype(np.int16)
    template = np.clip(template.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    
    # Save template
    cv2.imwrite(output_path, template)
    print(f"Created template: {output_path} ({width}x{height})")
    
    return output_path


def create_alternative_template_v2(output_path: str):
    """
    Create an alternative template based on typical YouTube Shorts UI.
    This version uses a simpler, more iconic representation.
    """
    width, height = 80, 240
    
    # Create template with dark background (YouTube dark mode)
    template = np.ones((height, width, 3), dtype=np.uint8) * 30
    
    center_x = width // 2
    
    # Like button (heart)
    like_y = 40
    # Simple heart shape using two circles and triangle
    cv2.circle(template, (center_x - 10, like_y - 10), 12, (255, 255, 255), -1)
    cv2.circle(template, (center_x + 10, like_y - 10), 12, (255, 255, 255), -1)
    pts = np.array([
        [center_x - 20, like_y],
        [center_x + 20, like_y],
        [center_x, like_y + 25]
    ], dtype=np.int32)
    cv2.fillPoly(template, [pts], (255, 255, 255))
    
    # Comment button (speech bubble)
    comment_y = 120
    cv2.ellipse(template, (center_x, comment_y), (20, 16), 0, 0, 360, (255, 255, 255), 3)
    # Tail
    cv2.line(template, (center_x - 10, comment_y + 12), (center_x - 15, comment_y + 25), (255, 255, 255), 3)
    
    # Share button (arrow)
    share_y = 200
    # Arrow pointing right
    cv2.arrowedLine(template, (center_x - 15, share_y), (center_x + 15, share_y), (255, 255, 255), 3, tipLength=0.4)
    
    cv2.imwrite(output_path, template)
    print(f"Created alternative template: {output_path} ({width}x{height})")
    
    return output_path


if __name__ == "__main__":
    # Create assets directory if it doesn't exist
    assets_dir = Path(__file__).parent / "assets"
    assets_dir.mkdir(exist_ok=True)
    
    # Create default template
    template_path = assets_dir / "shorts_ui_template.png"
    create_shorts_template(str(template_path))
    
    # Create alternative template
    alt_path = assets_dir / "shorts_ui_template_v2.png"
    create_alternative_template_v2(str(alt_path))
    
    print("\nTemplate generation complete!")
    print(f"Place your actual captured template at: {template_path}")
    print("\nTip: For best results, capture the Like/Comment/Share buttons")
    print("from an actual YouTube Shorts recording at 1920x1080 resolution.")
