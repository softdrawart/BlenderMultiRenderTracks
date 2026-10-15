bl_info = {
    "name": "Structured NLA Sequence Render",
    "author": "Mikhail Lebedev (Modified)",
    "version": (1, 1, 0),
    "blender": (4, 0, 0),
    "location": "3d Viewport > Animation Panel",
    "description": "Renders active armature NLA tracks to specific structured folders",
    "category": "Animation",
}
    
import bpy
import json
import os
import subprocess

# --- HELPERS ---

def get_ffmpeg_path():
    blender_dir = os.path.dirname(bpy.app.binary_path)
    for root, dirs, files in os.walk(blender_dir):
        for file in files:
            if file.lower() in ('ffmpeg.exe', 'ffmpeg'):
                return os.path.join(root, file)
    return None

def clean_track_name(name):
    """Removes _down, _up, down_, up_ from track names"""
    n = name.lower()
    # Replace mid-string
    n = n.replace('_down_', '_').replace('_up_', '_')
    # Replace prefixes
    if n.startswith('down_'): n = n[5:]
    if n.startswith('up_'): n = n[3:]
    # Replace postfixes
    if n.endswith('_down'): n = n[:-5]
    if n.endswith('_up'): n = n[:-3]
    
    # In the rare case the name was just "down" or "up"
    if not n or n in ('up', 'down'):
        return name 
        
    # Return with original capitalization where possible (simple title case approximation)
    # or just return the clean lowercase string as it's safe for paths.
    return n

def get_rendered_status(render_list):
    finished = []
    valid_exts = {'.png', '.jpg', '.jpeg', '.exr', '.bmp', '.tif', '.tiff', '.tga'}
    
    for i, prop in enumerate(render_list):
        expected = prop.frame_end - prop.frame_start + 1
        if expected <= 0: continue
            
        abs_path = bpy.path.abspath(prop.output_path)
        if not os.path.exists(abs_path): continue
            
        count = 0
        try:
            for f in os.listdir(abs_path):
                if os.path.isfile(os.path.join(abs_path, f)):
                    ext = os.path.splitext(f)[1].lower()
                    if ext in valid_exts:
                        count += 1
        except Exception:
            pass
            
        if count >= expected:
            finished.append(i)
            
    return finished

# --- DATA STRUCTURE ---

class RENDER_Props(bpy.types.PropertyGroup):
    enabled: bpy.props.BoolProperty(default=True)
    rig_name: bpy.props.StringProperty()
    scene_name: bpy.props.StringProperty()
    view_name: bpy.props.StringProperty()
    cam_name: bpy.props.StringProperty()
    track_name: bpy.props.StringProperty()
    frame_start: bpy.props.IntProperty(default=0)
    frame_end: bpy.props.IntProperty(default=0)
    output_path: bpy.props.StringProperty(maxlen=1024, subtype='DIR_PATH')

# --- OPERATORS ---

class RENDER_OT_StructuredNLARender(bpy.types.Operator):
    bl_idname = "render.structured_nla_render"
    bl_label = "Render Structured NLA Tracks"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        path = bpy.data.workspaces[0].simple_render_root_path
        root_path = bpy.path.abspath(path)
        if not root_path or root_path == "//":
            self.report({'ERROR'}, "Please set a valid root render path first.")
            return {'CANCELLED'}

        workspace = bpy.data.workspaces[0]
        props = workspace.render_panel_props
        props.clear() # Clear any old render jobs

        tracks_queued = 0

        # Loop through all scenes in the file
        for scene in bpy.data.scenes:
            scene_name_lower = scene.name.lower()
            
            # Check 1: Target Direction
            if "down" in scene_name_lower:
                target_dir = "down"
            elif "up" in scene_name_lower:
                target_dir = "up"
            else:
                continue # Skip scene if neither direction is found
                
            # Check 2: Body Part
            if "head" in scene_name_lower:
                body_part = "Head"
            elif "body" in scene_name_lower:
                body_part = "Body"
            else:
                continue # Skip scene if no body part is found
                
            target_armature = None
            armatures = [obj for obj in scene.objects if obj.type == 'ARMATURE']
            for armature in armatures:
                armature_name = armature.name.lower()
                
                if "metarig" in armature_name:
                    continue
                    
                if "_rig" in armature_name or "rig_" in armature_name:
                    target_armature = armature
                    break
            
            if not target_armature:
                self.report({'WARNING'}, f"No valid armature with 'rig' affix found in scene '{scene.name}'")
                print(f"Error: No valid armature with 'rig' affix found in scene '{scene.name}'")
                continue
                
            if not target_armature.animation_data or not target_armature.animation_data.nla_tracks:
                continue
            else:
                print(f"Found {len(target_armature.animation_data.nla_tracks)} NLA tracks in armature '{target_armature.name}' of scene '{scene.name}'")

            # Loop through NLA Tracks
            for track in target_armature.animation_data.nla_tracks:
                track_name_lower = track.name.lower()
                
                # Track Filter
                if target_dir == "down" and "up" in track_name_lower:
                    continue
                if target_dir == "up" and "down" in track_name_lower:
                    continue
                    
                # Clean track name
                clean_name = clean_track_name(track.name)
                
                # Path Construction: (Root) -> (Body Part) -> (Clean Track Name) -> (Target Direction)
                track_folder = os.path.join(root_path, body_part, clean_name, target_dir)
                
                # If the folder exists, skip it (do not overwrite)
                if os.path.exists(track_folder):
                    print(f"Skipping track '{track.name}' in scene '{scene.name}' because folder '{track_folder}' already exists.")
                    continue
                    
                # Create the trailing slash so Blender knows it's a directory
                output_path = os.path.join(track_folder, "")

                # Queue it up
                prop = props.add()
                prop.enabled = True
                prop.rig_name = target_armature.name
                prop.scene_name = scene.name
                
                # Default to first view layer of the scene
                prop.view_name = scene.view_layers[0].name if scene.view_layers else ""
                
                cam = scene.camera
                prop.cam_name = cam.name if cam else "NONE"
                    
                prop.track_name = track.name
                prop.output_path = output_path
                
                # Fetch frame range from the track
                if len(track.strips) > 0:
                    prop.frame_start = int(track.strips[0].frame_start_ui)
                    prop.frame_end = int(track.strips[0].frame_end_ui) - 1
                    
                tracks_queued += 1

        if tracks_queued == 0:
            self.report({'INFO'}, "All valid track folders already exist or no tracks found. Nothing to render.")
            return {'CANCELLED'}

        # Invoke the existing render loop
        bpy.ops.render.render_seq_operator('INVOKE_DEFAULT', render_type='ANIMATION')
        self.report({'INFO'}, f"Queued {tracks_queued} tracks for rendering.")
        return {'FINISHED'}

class RENDER_SEQ_OT(bpy.types.Operator):
    bl_idname = "render.render_seq_operator"
    bl_label = "Render Sequence Operator"

    render_type: bpy.props.EnumProperty(
        name="Render Type",
        items=[
            ('ANIMATION', "Animation", "Render using the standard animation render"),
            ('OPENGL', "OpenGL", "Render using OpenGL rendering")
        ],
        default='ANIMATION'
    )
    
    index = 0
    render_list = []
    stop = False
    rendering = False
    _timer = None
    
    def set_render_settings(self, rig_name, scene_name, cam_name, view_name, track_name, frame_start, frame_end, output_path, fps):
        scene = bpy.data.scenes.get(scene_name)
        if scene is None: return False
        
        bpy.context.window.scene = scene
        view = scene.view_layers.get(view_name)
        if view is None: return False
        
        bpy.context.window.view_layer = view
                    
        armature_obj = bpy.data.objects.get(rig_name)
        if armature_obj is None or armature_obj.type != 'ARMATURE': return False
        
        track_index = armature_obj.animation_data.nla_tracks.find(track_name)
        if track_index == -1: return False
        else:
            if armature_obj.animation_data.action:
                try: armature_obj.animation_data.action = None
                except AttributeError: pass
            for track in armature_obj.animation_data.nla_tracks:
                track.mute = True
            armature_obj.animation_data.nla_tracks[track_index].mute = False
        
        cam_obj = bpy.data.objects.get(cam_name)
        if cam_obj and cam_obj.type == 'CAMERA':
            scene.camera = cam_obj

        scene.frame_start = frame_start
        scene.frame_end = frame_end
        scene.render.fps = fps
        scene.render.use_file_extension = True
        scene.render.image_settings.color_mode = 'RGBA'
        scene.render.image_settings.file_format = 'PNG' 
        scene.render.filepath = output_path
        
        if scene.node_tree and scene.node_tree.nodes and len(scene.node_tree.nodes) > 0:
            for node in [node for node in scene.node_tree.nodes if node.type == 'OUTPUT_FILE']:
                node.base_path = output_path
        
        bpy.context.scene.render.filepath = output_path
        return True 
    
    def pre(self, scene, context=None):
        try: self.rendering = True
        except ReferenceError: pass
        
    def complete(self, scene, context=None):
        try:
            workspace = bpy.data.workspaces[0]
            try: finished_list = json.loads(workspace.render_finished_ids)
            except: finished_list = []
            
            if self.index not in finished_list:
                finished_list.append(self.index)
            workspace.render_finished_ids = json.dumps(finished_list)
            
            self.index += 1
            workspace.render_current_idx = self.index
            self.rendering = False
            
            for window in bpy.context.window_manager.windows:
                for area in window.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()
        except ReferenceError: pass
        
    def canceled(self, scene, context=None):
        try: self.stop = True
        except ReferenceError: pass
    
    def execute(self, context):
        if self.pre in bpy.app.handlers.render_pre: bpy.app.handlers.render_pre.remove(self.pre)
        if self.complete in bpy.app.handlers.render_complete: bpy.app.handlers.render_complete.remove(self.complete)
        if self.canceled in bpy.app.handlers.render_cancel: bpy.app.handlers.render_cancel.remove(self.canceled)
            
        self.index = 0
        self.stop = False
        self.rendering = False
        self.props = props = bpy.data.workspaces[0]
        self.render_list = props.render_panel_props
        self.props.render_current_idx = 0

        finished_list = get_rendered_status(self.render_list)
        self.props.render_finished_ids = json.dumps(finished_list)
        
        bpy.app.handlers.render_pre.append(self.pre)
        bpy.app.handlers.render_complete.append(self.complete)
        bpy.app.handlers.render_cancel.append(self.canceled)
        
        self._timer = bpy.context.window_manager.event_timer_add(0.5, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
        
    def modal(self, context, event):
        if event.type == 'TIMER':
            if self.index >= len(self.render_list) or self.stop:
                if self.pre in bpy.app.handlers.render_pre: bpy.app.handlers.render_pre.remove(self.pre)
                if self.complete in bpy.app.handlers.render_complete: bpy.app.handlers.render_complete.remove(self.complete)
                if self.canceled in bpy.app.handlers.render_cancel: bpy.app.handlers.render_cancel.remove(self.canceled)

                bpy.context.window_manager.event_timer_remove(self._timer)
                bpy.data.workspaces[0].render_current_idx = -1 
                return {'FINISHED'}
            
            elif not self.rendering:
                if self.render_list[self.index].enabled:
                    render_data = self.render_list[self.index]
                    bpy.data.workspaces[0].render_current_idx = self.index 
                    
                    # Create the directory right before rendering
                    abs_path = bpy.path.abspath(render_data.output_path)
                    if not os.path.exists(abs_path):
                        os.makedirs(abs_path)
                    
                    success = self.set_render_settings(
                        render_data.rig_name, render_data.scene_name, render_data.cam_name,
                        render_data.view_name, render_data.track_name, render_data.frame_start,
                        render_data.frame_end, render_data.output_path, self.props.render_fps
                    )
                    
                    if not success:
                        bpy.data.workspaces[0].render_current_idx = -1
                        return {'FINISHED'}

                    if self.render_type == 'ANIMATION':
                        bpy.ops.render.render('INVOKE_DEFAULT', animation=True, write_still=True)
                        
                    elif self.render_type == 'OPENGL':
                        self.pre(context.scene)
                        bpy.ops.render.opengl(animation=True, write_still=True)

                        ffmpeg_path = get_ffmpeg_path()
                        if ffmpeg_path:
                            out_dir = bpy.path.abspath(render_data.output_path)
                            input_pattern = os.path.join(out_dir, "%04d.png")
                            gif_path = os.path.join(out_dir, f"{render_data.track_name}.gif")

                            cmd = [
                                ffmpeg_path, '-y', '-framerate', str(self.props.render_fps),
                                '-start_number', str(render_data.frame_start), '-i', input_pattern,
                                '-vf', 'split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse',
                                '-loop', '0', gif_path
                            ]
                            try: subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                            except Exception as e: print(f"FFmpeg conversion failed: {e}")
                        
                        self.complete(context.scene)
                else:
                    self.index += 1
                    bpy.data.workspaces[0].render_current_idx = self.index
        return {'PASS_THROUGH'}

# --- UI PANEL ---

class RENDER_PT_SimplePanel(bpy.types.Panel):
    bl_idname = 'RENDER_PT_SimplePanel'
    bl_label = 'Structured NLA Render'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'render'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        
        # Path Chooser
        layout.prop(bpy.data.workspaces[0], "simple_render_root_path", text="Root Path")
        
        # Render Button
        layout.separator()
        layout.operator("render.structured_nla_render", text="Render Structured Sequences", icon='RENDER_ANIMATION')


classes = (
    RENDER_Props,
    RENDER_SEQ_OT,
    RENDER_OT_StructuredNLARender,
    RENDER_PT_SimplePanel,
)

def register():
    for my_class in classes: bpy.utils.register_class(my_class)
    
    bpy.types.WorkSpace.simple_render_root_path = bpy.props.StringProperty(
        name="Root Path",
        description="Select the root folder to save your renders",
        default="//render/",
        subtype='DIR_PATH'
    )
    
    bpy.types.WorkSpace.render_panel_props = bpy.props.CollectionProperty(type=RENDER_Props)
    bpy.types.WorkSpace.render_fps = bpy.props.IntProperty(name="fps:", default=12)
    bpy.types.WorkSpace.render_current_idx = bpy.props.IntProperty(name="", default=-1)
    bpy.types.WorkSpace.render_finished_ids = bpy.props.StringProperty(name="", default="[]")

def unregister():
    for my_class in classes: bpy.utils.unregister_class(my_class)
    
    del bpy.types.WorkSpace.simple_render_root_path
    del bpy.types.WorkSpace.render_panel_props
    del bpy.types.WorkSpace.render_fps
    del bpy.types.WorkSpace.render_current_idx
    del bpy.types.WorkSpace.render_finished_ids
            
if __name__ == '__main__':
    register()
