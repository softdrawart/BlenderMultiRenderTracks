bl_info = {
    "name": "Render Sequences",
    "author": "Mikhail Lebedev",
    "version": (1, 4, 5),
    "blender": (4, 0, 0),
    "location": "3d Viewport > Animation Panel",
    "description": "Render sequences of animation with bulk reordering and undo support",
    "category": "Animation",
}


if "bpy" in locals():
    import importlib
    importlib.reload(utils)
    importlib.reload(properties)
    importlib.reload(operators)
    importlib.reload(ui)
else:
    import bpy
    from . import utils, properties, operators, ui

modules = (
    properties,
    operators,
    ui,
)

def register():
    for mod in modules:
        mod.register()

def unregister():
    for mod in reversed(modules): # Best practice is to unregister in reverse order
        mod.unregister()

