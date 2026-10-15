import bpy
import os
from .properties import *
from .utils import *
import subprocess
import json

# --- OPERATORS ---

class RENDER_OT_AddStructuredTracks(bpy.types.Operator):
    bl_idname = "render.add_structured_tracks"
    bl_label = "Add Structured Sequences"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        workspace = bpy.data.workspaces[0]
        path = workspace.simple_render_root_path
        root_path = bpy.path.abspath(path)
        
        if not root_path or root_path == "//":
            self.report({'ERROR'}, "Please set a valid root render path in the panel.")
            return {'CANCELLED'}

        props = workspace.render_panel_props
        tracks_added = 0

        for scene in bpy.data.scenes:
            scene_name_lower = scene.name.lower()
            
            if "down" in scene_name_lower: target_dir = "down"
            elif "up" in scene_name_lower: target_dir = "up"
            else: continue
                
            if "head" in scene_name_lower: body_part = "Head"
            elif "body" in scene_name_lower: body_part = "Body"
            else: continue
                
            target_armature = next((obj for obj in scene.objects if obj.type == 'ARMATURE' and "metarig" not in obj.name.lower() and ("_rig" in obj.name.lower() or "rig_" in obj.name.lower())), None)
            
            if not target_armature or not target_armature.animation_data or not target_armature.animation_data.nla_tracks:
                continue

            for track in target_armature.animation_data.nla_tracks:
                track_name_lower = track.name.lower()
                
                if (target_dir == "down" and "up" in track_name_lower) or (target_dir == "up" and "down" in track_name_lower):
                    continue
                    
                clean_name = clean_track_name(track.name)
                track_folder = os.path.join(root_path, body_part, clean_name, target_dir, "")

                prop = props.add()
                prop.enabled = True
                prop.rig_name = target_armature.name
                prop.scene_name = scene.name
                prop.view_name = scene.view_layers[0].name if scene.view_layers else ""
                prop.cam_name = scene.camera.name if scene.camera else "NONE"
                prop.track_name = track.name
                prop.output_path = track_folder
                
                if len(track.strips) > 0:
                    prop.frame_start = int(track.strips[0].frame_start_ui)
                    prop.frame_end = int(track.strips[0].frame_end_ui) - 1
                    
                tracks_added += 1

        self.report({'INFO'}, f"Added {tracks_added} structured tracks to the list.")
        return {'FINISHED'}
    
class CLEAR_OT_collection_visibility(bpy.types.Operator):
    bl_idname = "view3d.clear_collection_visibility"
    bl_label = "Clear Collection Visibility"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty()
    def execute(self, context):
        property = bpy.data.workspaces[0].render_panel_props[self.index]
        property.collection_visibility = ''
        return {'FINISHED'}
    
class STORE_OT_collection_visibility(bpy.types.Operator):
    bl_idname = "view3d.store_collection_visibility"
    bl_label = "Store Collection Visibility"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty()
    def execute(self, context):
        property = bpy.data.workspaces[0].render_panel_props[self.index]
        property.collection_visibility = json.dumps(get_collection_path(bpy.context.view_layer.layer_collection))
        return {'FINISHED'}

class RESTORE_OT_collection_visibility(bpy.types.Operator):
    bl_idname = "view3d.restore_collection_visibility"
    bl_label = "Restore Properties"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty() 
    def execute(self, context):
        property = bpy.data.workspaces[0].render_panel_props[self.index]
        
        scene = bpy.data.scenes.get(property.scene_name)
        if scene: context.window.scene = scene
        else: return {'CANCELLED'}

        view_layer = scene.view_layers.get(property.view_name)
        if view_layer: context.window.view_layer = view_layer

        if property.cam_name and property.cam_name != "NONE":
            cam_obj = bpy.data.objects.get(property.cam_name)
            if cam_obj and cam_obj.type == 'CAMERA': scene.camera = cam_obj

        arm_obj = bpy.data.objects.get(property.rig_name)
        if arm_obj and arm_obj.type == 'ARMATURE' and arm_obj.animation_data:
            if arm_obj.animation_data.action:
                try: arm_obj.animation_data.action = None
                except AttributeError: pass 
                
            for track in arm_obj.animation_data.nla_tracks:
                if track.name == property.track_name: track.mute = False
                else: track.mute = True  

        scene.frame_start = property.frame_start
        scene.frame_end = property.frame_end

        scene.render.filepath = property.output_path

        if property.collection_visibility:
            try:
                visibility_dict = json.loads(property.collection_visibility)
                set_collection_visibility(visibility_dict)
            except Exception: pass

        return {'FINISHED'}

class RENDER_OT_CopyProperty(bpy.types.Operator):
    """Copy parameter to all enabled blocks"""
    bl_idname = "render.copy_property"
    bl_label = "Copy Parameter"
    bl_options = {'REGISTER', 'UNDO'}
    
    source_index: bpy.props.IntProperty()
    property_name: bpy.props.StringProperty()
    
    def execute(self, context):
        props = bpy.data.workspaces[0].render_panel_props
        if self.source_index >= len(props): return {'CANCELLED'}
            
        val = getattr(props[self.source_index], self.property_name)
        
        for i, p in enumerate(props):
            if p.enabled and i != self.source_index:
                try:
                    setattr(p, self.property_name, val)
                except TypeError:
                    pass # Ignore enum validation errors
        return {'FINISHED'}


class RENDER_OT_MoveRender(bpy.types.Operator):
    bl_idname = "render.move_render"
    bl_label = "Move Layer Item"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty()
    direction: bpy.props.EnumProperty(items=[('UP', 'Up', ''), ('DOWN', 'Down', '')])
    def execute(self, context):
        props = bpy.data.workspaces[0].render_panel_props
        if self.direction == 'UP' and self.index > 0:
            props.move(self.index, self.index - 1)
        elif self.direction == 'DOWN' and self.index < len(props) - 1:
            props.move(self.index, self.index + 1)
        return {'FINISHED'}

class RENDER_OT_MoveSelectedTracks(bpy.types.Operator):
    bl_idname = "render.move_selected_tracks"
    bl_label = "Move Selected Layer Items"
    bl_options = {'REGISTER', 'UNDO'}
    direction: bpy.props.EnumProperty(items=[('UP', 'Up', ''), ('DOWN', 'Down', '')])
    def execute(self, context):
        props = bpy.data.workspaces[0].render_panel_props
        count = len(props)
        if count <= 1: return {'FINISHED'}
        if self.direction == 'UP':
            for i in range(count):
                if props[i].enabled and i > 0: props.move(i, i - 1)
        else:
            for i in reversed(range(count)):
                if props[i].enabled and i < count - 1: props.move(i, i + 1)
        return {'FINISHED'}

class RENDER_OT_AddAllTracks(bpy.types.Operator):
    bl_idname = "render.add_all_tracks"
    bl_label = "Add All Tracks of Active Armature"
    bl_options = {'REGISTER', 'UNDO'}
    @classmethod
    def poll(cls, context):
        arm = context.active_object
        return arm and arm.type == 'ARMATURE' and arm.animation_data and len(arm.animation_data.nla_tracks) > 0
    def execute(self, context):
        workspace = bpy.data.workspaces[0]
        props = workspace.render_panel_props  
        arm = context.active_object  
        camera = None 
        scene = context.scene.name
        view = context.view_layer.name

        existing = {p.track_name: p.character_name for p in props}
        c_name = workspace.render_character_name

        if arm.animation_data and arm.animation_data.nla_tracks:
            for track in arm.animation_data.nla_tracks:
                if (track.name not in existing) or (existing[track.name] != c_name):
                    prop = props.add()
                    prop.character_name = c_name
                    prop.rig_name = arm.name
                    prop.scene_name = scene
                    prop.view_name = view
                    prop.track_name = track.name
                    if camera: prop.cam_name = camera.name
        return {'FINISHED'}

class RENDER_OT_UpdateTrackTime(bpy.types.Operator):
    bl_idname = "render.update_track_time"
    bl_label = "update selected tracks"
    bl_options = {'REGISTER', 'UNDO'}
    def execute(self, context):
        props = bpy.data.workspaces[0].render_panel_props
        for prop in props:
            if prop.enabled and prop.track_name:
                old_name = prop.track_name
                prop.track_name = old_name
        return {'FINISHED'}

class RENDER_OT_DuplicateTracks(bpy.types.Operator):
    bl_idname = "render.duplicate_tracks"
    bl_label = "duplicate selected tracks"
    bl_options = {'REGISTER', 'UNDO'}
    @classmethod
    def poll(cls, context):
        tracks = bpy.data.workspaces[0].render_panel_props
        return len(tracks) > 0 and True in [t.enabled for t in tracks]
    def execute(self, context):
        props = bpy.data.workspaces[0].render_panel_props
        for i in range(len(props) - 1, -1, -1):
            initial = props[i]
            if initial.enabled:
                duplicate = props.add()
                copy_render_props(initial, duplicate)
                props.move(len(props) - 1, i + 1)
        return {'FINISHED'}

class RENDER_OT_DeleteTracks(bpy.types.Operator):
    bl_idname = "render.delete_tracks"
    bl_label = "delete selected tracks"
    bl_options = {'REGISTER', 'UNDO'}
    def execute(self, context):
        props = bpy.data.workspaces[0].render_panel_props
        for index in reversed(range(len(props))):  
            if props[index].enabled: props.remove(index)  
        return {'FINISHED'}

class RENDER_OT_AddRender(bpy.types.Operator):
    bl_idname = "render.add_render"
    bl_label = "Create new render"
    bl_options = {'REGISTER', 'UNDO'}
    def execute(self, context):
        bpy.data.workspaces[0].render_panel_props.add()
        return {'FINISHED'}
    
class RENDER_OT_DeleteRender(bpy.types.Operator):
    bl_idname = "render.delete_render"
    bl_label = "Delete render"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty()
    def execute(self, context):
        bpy.data.workspaces[0].render_panel_props.remove(self.index)
        return {'FINISHED'}

class RENDER_OT_DuplicateRender(bpy.types.Operator):
    bl_idname = "render.duplicate_render"
    bl_label = "Duplicate render"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty()
    def execute(self, context):
        props = bpy.data.workspaces[0].render_panel_props
        initial = props[self.index]
        duplicate = props.add()
        copy_render_props(initial, duplicate)
        props.move(len(props) - 1, self.index + 1)
        return {'FINISHED'}

class RENDER_OT_CheckRenderStatus(bpy.types.Operator):
    bl_idname = "render.check_status"
    bl_label = "Check Rendered Status"
    bl_options = {'REGISTER', 'UNDO'}
    def execute(self, context):
        props = bpy.data.workspaces[0].render_panel_props
        finished_list = get_rendered_status(props)
        bpy.data.workspaces[0].render_finished_ids = json.dumps(finished_list)
        self.report({'INFO'}, f"Checked files: {len(finished_list)} blocks fully rendered.")
        return {'FINISHED'}

class RENDER_SEQ_OT(bpy.types.Operator):
    bl_idname = "render.render_seq_operator"
    bl_label = "Render Sequence Operator"

    render_type: bpy.props.EnumProperty(
        name="Render Type",
        description="Choose the type of rendering to perform",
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
        bpy.ops.view3d.restore_collection_visibility(index=self.index)
                    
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
        scene.render.image_settings.file_format = 'PNG' # Enforcing PNG formatting for the GIF generator
        scene.render.filepath = output_path
        
        """ if scene.node_tree and scene.node_tree.nodes and len(scene.node_tree.nodes) > 0:
            for node in [node for node in scene.node_tree.nodes if node.type == 'OUTPUT_FILE']:
                node.base_path = output_path """
        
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
                    
                    success = self.set_render_settings(
                        render_data.rig_name, render_data.scene_name, render_data.cam_name,
                        render_data.view_name, render_data.track_name, render_data.frame_start,
                        render_data.frame_end, render_data.output_path, self.props.render_fps
                    )
                    if not success:
                        bpy.data.workspaces[0].render_current_idx = -1
                        return {'FINISHED'}

                    if self.render_type == 'ANIMATION':
                        # Standard render uses INVOKE_DEFAULT and background threads, relying on app.handlers
                        bpy.ops.render.render('INVOKE_DEFAULT', animation=True, write_still=True)
                        
                    elif self.render_type == 'OPENGL':
                        # 1. Manually set rendering status
                        self.pre(context.scene)
                        
                        # 2. Render synchronously (EXEC_DEFAULT is implied when the string is omitted)
                        bpy.ops.render.opengl(animation=True, write_still=True)

                        # 3. Use bundled FFmpeg to convert the sequence into a GIF
                        ffmpeg_path = get_ffmpeg_path()
                        if ffmpeg_path:
                            out_dir = bpy.path.abspath(render_data.output_path)
                            input_pattern = os.path.join(out_dir, "%04d.png")
                            gif_path = os.path.join(out_dir, f"{render_data.track_name}.gif")

                            cmd = [
                                ffmpeg_path,
                                '-y', # Overwrite existing
                                '-framerate', str(self.props.render_fps),
                                '-start_number', str(render_data.frame_start),
                                '-i', input_pattern,
                                # Generate high quality palette and render gif
                                '-vf', 'split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse',
                                '-loop', '0',
                                gif_path
                            ]
                            try:
                                subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                            except Exception as e:
                                print(f"FFmpeg conversion failed: {e}")
                        
                        # 4. Manually call complete to step to the next sequence index
                        self.complete(context.scene)
                        
                else:
                    self.index += 1
                    bpy.data.workspaces[0].render_current_idx = self.index
        return {'PASS_THROUGH'}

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
            armature_name = workspace.armature_structured_render #string
            armature = bpy.data.objects.get(armature_name) if armature_name else None
            def check_armature_validity(armature):
                if armature and armature.type == 'ARMATURE':
                    if "metarig" in armature.name.lower():
                        return False
                    if not armature.animation_data or not armature.animation_data.nla_tracks:
                        return False
                    if ("_rig" in armature.name.lower() or "rig_" in armature.name.lower()):
                        return True
                else:
                    return False
            
            if check_armature_validity(armature): 
                target_armature = armature
            else:
                armatures = [obj for obj in scene.objects if obj.type == 'ARMATURE']
                for armature in armatures:
                    armature_name = armature.name.lower()
                    
                    if not check_armature_validity(armature):
                        continue
                    else:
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


classes = (
    RENDER_SEQ_OT,
    RENDER_OT_StructuredNLARender,
    RENDER_OT_CopyProperty,
    RENDER_OT_AddRender,
    RENDER_OT_DeleteRender,
    RENDER_OT_DuplicateRender,
    RENDER_OT_UpdateTrackTime,
    RENDER_OT_DeleteTracks,
    RENDER_OT_AddAllTracks,
    RENDER_OT_CheckRenderStatus,
    STORE_OT_collection_visibility,
    RESTORE_OT_collection_visibility,
    CLEAR_OT_collection_visibility,
    RENDER_OT_DuplicateTracks,
    RENDER_OT_MoveRender,
    RENDER_OT_MoveSelectedTracks,
    RENDER_OT_AddStructuredTracks,
)

def register():
    for my_class in classes: bpy.utils.register_class(my_class)

def unregister():
    for my_class in classes: bpy.utils.unregister_class(my_class)
            
if __name__ == '__main__':
    register()
