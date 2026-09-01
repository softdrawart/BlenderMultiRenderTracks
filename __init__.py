bl_info = {
    "name": "Render Sequences",
    "author": "Mikhail Lebedev",
    "version": (1, 4, 5),
    "blender": (4, 0, 0),
    "location": "3d Viewport > Animation Panel",
    "description": "Render sequences of animation with bulk reordering and undo support",
    "category": "Animation",
}

from .NLA_render_animation_tracks import register, unregister

__all__ = ("bl_info", "register", "unregister")

