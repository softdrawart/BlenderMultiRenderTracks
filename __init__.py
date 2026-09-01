bl_info = {
    "name": "Render Sequences",
    "author": "Mikhail Lebedev",
    "version": (1, 5, 0),
    "blender": (4, 0, 0),
    "location": "3d Viewport > Animation Panel",
    "description": "Render sequences of animation with bulk reordering and undo support",
    "category": "Animation",
}
if "bpy" in locals():
    import importlib
    if "NLA_render_animation_tracks" in locals():
        importlib.reload(NLA_render_animation_tracks)
else:
    from . import NLA_render_animation_tracks

import bpy

def register():
    NLA_render_animation_tracks.register()

def unregister():
    NLA_render_animation_tracks.unregister()

