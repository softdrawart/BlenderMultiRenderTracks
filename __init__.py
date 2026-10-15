bl_info = {
    "name": "Render Sequences",
    "author": "Mikhail Lebedev",
    "version": (1, 4, 5),
    "blender": (4, 0, 0),
    "location": "3d Viewport > Animation Panel",
    "description": "Render sequences of animation with bulk reordering and undo support",
    "category": "Animation",
}


module_names = (
    "NLA_render_animation_tracks",
    "NLA_simple_render_animation_tracks",
)

if "bpy" in locals():
    import importlib
    importlib.reload(NLA_render_animation_tracks)
    importlib.reload(NLA_simple_render_animation_tracks)
else:
    from . import NLA_render_animation_tracks
    from . import NLA_simple_render_animation_tracks

import bpy

# Store the actual module objects, not strings
modules = (
    NLA_render_animation_tracks,
    NLA_simple_render_animation_tracks,
)

def register():
    for mod in modules:
        mod.register()

def unregister():
    for mod in reversed(modules): # Best practice is to unregister in reverse order
        mod.unregister()

