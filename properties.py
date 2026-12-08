import bpy
from .utils import get_track_folder_name, get_track_frame_range

CHARACTER_NAME = "character"

# --- GLOBAL CACHE FOR ENUMS (PREVENTS MEMORY CORRUPTION/UTF-8 ERRORS) ---
enum_cache = {}

def get_scene_items(self, context):
    enum_cache['scenes'] = [(sc.name, sc.name, '') for sc in bpy.data.scenes]
    if not enum_cache['scenes']: enum_cache['scenes'] = [("NONE", "None", "")]
    return enum_cache['scenes']

def get_view_items(self, context):
    sc = bpy.data.scenes.get(self.scene_name)
    if sc:
        enum_cache[f'views_{self.scene_name}'] = [(l.name, l.name, '') for l in sc.view_layers]
        return enum_cache[f'views_{self.scene_name}']
    enum_cache['views_none'] = [("NONE", "None", "")]
    return enum_cache['views_none']

def get_cam_items(self, context):
    enum_cache['cams'] = [("NONE", "None", "")] + [(o.name, o.name, '') for o in bpy.data.objects if o.type == 'CAMERA']
    return enum_cache['cams']

# --- PROPERTY UPDATES ---

def update_time(self, context):
    update_output_folder(self, context) 
    if not self.track_name: return
    arm_data = bpy.data.objects.get(self.rig_name)
    track_index = arm_data.animation_data.nla_tracks.find(self.track_name) if arm_data and arm_data.animation_data and arm_data.animation_data.nla_tracks else None
    if track_index is not None and track_index != -1:
        frame_range = get_track_frame_range(arm_data.animation_data.nla_tracks[track_index])
        if frame_range:
            self.frame_start, self.frame_end = frame_range

def update_output_folder(self, context):
    output = "//..\\render\\"
    
    match self.character_name:
        case '': pass
        case 'scene': output += f"{self.scene_name}\\"
        case 'view_layer': output += f"{self.view_name}\\"
        case _: output += f"{self.character_name}\\"
            
    if self.track_name:
        output += f"{get_track_folder_name(self.track_name)}\\"
        
    self.output_path = output

def update_enable_all(self, context):
    workspace = context.workspace if context else None
    if not workspace:
        return
    props = workspace.render_panel_props
    if props and len(props) > 0:
        for prop in props:
            if prop.enabled != self.render_enable_all:
                prop.enabled = self.render_enable_all

def update_folded_all(self, context):
    workspace = context.workspace if context else None
    if not workspace:
        return
    props = workspace.render_panel_props
    if props and len(props) > 0:
        for prop in props:
            if prop.enabled:
                if prop.folded != self.render_folded_all:
                    prop.folded = self.render_folded_all




# --- DATA STRUCTURE ---

class RENDER_AddonPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    export_as_gif: bpy.props.BoolProperty(
        name="Export viewport renders as GIF",
        description="Automatically convert viewport sequence renders to GIF",
        default=True
    )
    ffmpeg_path: bpy.props.StringProperty(
        name="FFmpeg executable",
        description="Path to ffmpeg.exe (leave blank to search the Blender installation)",
        subtype='FILE_PATH'
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "export_as_gif")
        layout.prop(self, "ffmpeg_path")


class RENDER_Props(bpy.types.PropertyGroup):
    folded: bpy.props.BoolProperty(name="", default=True)
    enabled: bpy.props.BoolProperty(name="", description="Enable Render Layer", default=True)
    color: bpy.props.FloatVectorProperty(name="", subtype='COLOR', default=(0.5, 0.5, 0.5), min=0.0, max=1.0, description="Color tag for render prop")
    rig_name: bpy.props.StringProperty(description="Armature", update=update_output_folder)
    character_name: bpy.props.StringProperty(description="Name of the Character", default=CHARACTER_NAME, update=update_output_folder)
    scene_name: bpy.props.EnumProperty(items=get_scene_items, description="Scenes", update=update_output_folder)
    view_name: bpy.props.EnumProperty(items=get_view_items, description="View Layers", update=update_output_folder)
    cam_name: bpy.props.EnumProperty(items=get_cam_items, description="Cameras", update=update_output_folder)
    track_name: bpy.props.StringProperty(description="NLA track", update=update_time)
    frame_start: bpy.props.IntProperty(default=0, description="start:")
    frame_end: bpy.props.IntProperty(default=0, description="end:")
    output_path: bpy.props.StringProperty(description="Path to Directory", default="//..\\render\\", maxlen=1024, subtype='DIR_PATH')
    collection_visibility: bpy.props.StringProperty(description="Stored Collections Exclude parametr")


classes = (
    RENDER_AddonPreferences,
    RENDER_Props,
)

props = [
    "render_panel_props",
    "render_enable_all",
    "render_character_name",
    "render_folded_all",
    "render_current_idx",
    "render_finished_ids",
    "render_skip_finished",
    "color",
    "simple_render_root_path",
    "armature_structured_render"
]
        

def register():
    for my_class in classes: bpy.utils.register_class(my_class)

    bpy.types.WorkSpace.render_panel_props = bpy.props.CollectionProperty(type = RENDER_Props)
    bpy.types.WorkSpace.render_enable_all = bpy.props.BoolProperty(name="", default=False, update=update_enable_all)
    bpy.types.WorkSpace.render_character_name = bpy.props.StringProperty(name="character name", default=CHARACTER_NAME)
    bpy.types.WorkSpace.render_folded_all = bpy.props.BoolProperty(name="", default=True, update=update_folded_all)
    bpy.types.WorkSpace.render_current_idx = bpy.props.IntProperty(name="", default=-1)
    bpy.types.WorkSpace.render_finished_ids = bpy.props.StringProperty(name="", default="[]")
    bpy.types.WorkSpace.render_skip_finished = bpy.props.BoolProperty(name="Skip completed", default=False)
    bpy.types.WorkSpace.color = bpy.props.FloatVectorProperty(name="", subtype='COLOR', default=(0.5, 0.5, 0.5), min=0.0, max=1.0, description="Color tag for render prop")
    bpy.types.WorkSpace.simple_render_root_path = bpy.props.StringProperty(name="root path", default="//..\\render\\", maxlen=1024, subtype='DIR_PATH')
    bpy.types.WorkSpace.armature_structured_render = bpy.props.StringProperty(name="armature structured render", default="", description="Armature for structured render")

def unregister():
    for my_class in classes: bpy.utils.unregister_class(my_class)
    for prop in props:
        if hasattr(bpy.types.WorkSpace, prop): delattr(bpy.types.WorkSpace, prop)
            
if __name__ == '__main__':
    register()
