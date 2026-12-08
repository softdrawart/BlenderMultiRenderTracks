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
        workspace = context.workspace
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
                    
                track_folder_name = get_track_folder_name(track.name, target_dir)
                track_folder = os.path.join(root_path, body_part, track_folder_name, "")
                frame_range = get_track_frame_range(track)
                if frame_range is None:
                    continue

                prop = props.add()
                prop.enabled = True
                prop.rig_name = target_armature.name
                prop.scene_name = scene.name
                prop.view_name = scene.view_layers[0].name if scene.view_layers else ""
                prop.cam_name = scene.camera.name if scene.camera else "NONE"
                prop.track_name = track.name
                prop.output_path = track_folder
                prop.frame_start, prop.frame_end = frame_range
                    
                tracks_added += 1

        self.report({'INFO'}, f"Added {tracks_added} structured tracks to the list.")
        return {'FINISHED'}
    
class CLEAR_OT_collection_visibility(bpy.types.Operator):
    bl_idname = "view3d.clear_collection_visibility"
    bl_label = "Clear Collection Visibility"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty()
    def execute(self, context):
        props = context.workspace.render_panel_props
        if self.index < 0 or self.index >= len(props):
            return {'CANCELLED'}
        property = props[self.index]
        property.collection_visibility = ''
        return {'FINISHED'}
    
class STORE_OT_collection_visibility(bpy.types.Operator):
    bl_idname = "view3d.store_collection_visibility"
    bl_label = "Store Collection Visibility"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty()
    def execute(self, context):
        props = context.workspace.render_panel_props
        if self.index < 0 or self.index >= len(props):
            return {'CANCELLED'}
        property = props[self.index]
        property.collection_visibility = json.dumps(get_collection_path(context.view_layer.layer_collection))
        return {'FINISHED'}

class RESTORE_OT_collection_visibility(bpy.types.Operator):
    bl_idname = "view3d.restore_collection_visibility"
    bl_label = "Restore Properties"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty() 
    def execute(self, context):
        props = context.workspace.render_panel_props
        if self.index < 0 or self.index >= len(props):
            return {'CANCELLED'}
        property = props[self.index]
        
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
                set_collection_visibility(visibility_dict, view_layer)
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                self.report({'WARNING'}, f"Could not restore collection visibility: {exc}")

        return {'FINISHED'}

class RENDER_OT_CopyProperty(bpy.types.Operator):
    """Copy parameter to all enabled blocks"""
    bl_idname = "render.copy_property"
    bl_label = "Copy Parameter"
    bl_options = {'REGISTER', 'UNDO'}
    
    source_index: bpy.props.IntProperty()
    property_name: bpy.props.StringProperty()
    
    def execute(self, context):
        props = context.workspace.render_panel_props
        if self.source_index < 0 or self.source_index >= len(props): return {'CANCELLED'}
            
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
        props = context.workspace.render_panel_props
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
        props = context.workspace.render_panel_props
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
        workspace = context.workspace
        props = workspace.render_panel_props  
        arm = context.active_object  
        camera = context.scene.camera
        scene = context.scene.name
        view = context.view_layer.name

        existing = {
            (p.scene_name, p.rig_name, p.track_name, p.character_name)
            for p in props
        }
        c_name = workspace.render_character_name

        if arm.animation_data and arm.animation_data.nla_tracks:
            for track in arm.animation_data.nla_tracks:
                if get_track_frame_range(track) is None:
                    continue
                key = (scene, arm.name, track.name, c_name)
                if key not in existing:
                    prop = props.add()
                    prop.character_name = c_name
                    prop.rig_name = arm.name
                    prop.scene_name = scene
                    prop.view_name = view
                    prop.track_name = track.name
                    if camera: prop.cam_name = camera.name
                    existing.add(key)
        return {'FINISHED'}

class RENDER_OT_UpdateTrackTime(bpy.types.Operator):
    bl_idname = "render.update_track_time"
    bl_label = "update selected tracks"
    bl_options = {'REGISTER', 'UNDO'}
    def execute(self, context):
        props = context.workspace.render_panel_props
        for prop in props:
            if prop.enabled and prop.track_name:
                armature = bpy.data.objects.get(prop.rig_name)
                track = armature.animation_data.nla_tracks.get(prop.track_name) if armature and armature.animation_data else None
                frame_range = get_track_frame_range(track) if track else None
                if frame_range:
                    prop.frame_start, prop.frame_end = frame_range
                else:
                    self.report({'WARNING'}, f"Track '{prop.track_name}' has no strips or no longer exists.")
        return {'FINISHED'}

class RENDER_OT_DuplicateTracks(bpy.types.Operator):
    bl_idname = "render.duplicate_tracks"
    bl_label = "duplicate selected tracks"
    bl_options = {'REGISTER', 'UNDO'}
    @classmethod
    def poll(cls, context):
        tracks = context.workspace.render_panel_props
        return len(tracks) > 0 and True in [t.enabled for t in tracks]
    def execute(self, context):
        props = context.workspace.render_panel_props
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
        props = context.workspace.render_panel_props
        for index in reversed(range(len(props))):  
            if props[index].enabled: props.remove(index)  
        return {'FINISHED'}

class RENDER_OT_AddRender(bpy.types.Operator):
    bl_idname = "render.add_render"
    bl_label = "Create new render"
    bl_options = {'REGISTER', 'UNDO'}
    def execute(self, context):
        context.workspace.render_panel_props.add()
        return {'FINISHED'}
    
class RENDER_OT_DeleteRender(bpy.types.Operator):
    bl_idname = "render.delete_render"
    bl_label = "Delete render"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty()
    def execute(self, context):
        props = context.workspace.render_panel_props
        if 0 <= self.index < len(props):
            props.remove(self.index)
        return {'FINISHED'}

class RENDER_OT_DuplicateRender(bpy.types.Operator):
    bl_idname = "render.duplicate_render"
    bl_label = "Duplicate render"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty()
    def execute(self, context):
        props = context.workspace.render_panel_props
        if self.index < 0 or self.index >= len(props):
            return {'CANCELLED'}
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
        props = context.workspace.render_panel_props
        try:
            finished_list = get_rendered_status(props)
        except OSError as exc:
            self.report({'ERROR'}, f"Could not inspect render output files: {exc}")
            return {'CANCELLED'}
        context.workspace.render_finished_ids = json.dumps(finished_list)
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
    skip_completed: bpy.props.BoolProperty(
        name="Skip completed",
        description="Do not render jobs whose expected output frames already exist",
        default=False
    )
    
    def _capture_original_state(self, context):
        self.window = context.window
        self.original_scene = context.window.scene
        self.original_view_layer = context.window.view_layer
        self.scene_states = []
        for scene in bpy.data.scenes:
            view_states = [
                (view_layer, get_collection_path(view_layer.layer_collection))
                for view_layer in scene.view_layers
            ]
            self.scene_states.append((
                scene,
                scene.camera,
                scene.frame_current,
                scene.frame_start,
                scene.frame_end,
                scene.render.filepath,
                scene.render.use_file_extension,
                scene.render.image_settings.file_format,
                scene.render.image_settings.color_mode,
                view_states,
            ))

        self.armature_states = []
        for obj in bpy.data.objects:
            if obj.type == 'ARMATURE' and obj.animation_data:
                self.armature_states.append((
                    obj,
                    obj.animation_data.action,
                    [(track, track.mute) for track in obj.animation_data.nla_tracks],
                ))

    def _restore_original_state(self):
        for (
            scene, camera, frame_current, frame_start, frame_end, filepath, use_extension,
            file_format, color_mode, view_states
        ) in self.scene_states:
            scene.camera = camera
            scene.frame_set(frame_current)
            scene.frame_start = frame_start
            scene.frame_end = frame_end
            scene.render.filepath = filepath
            scene.render.use_file_extension = use_extension
            scene.render.image_settings.file_format = file_format
            scene.render.image_settings.color_mode = color_mode
            for view_layer, visibility in view_states:
                set_collection_visibility(visibility, view_layer)

        for armature, action, tracks in self.armature_states:
            if not armature.animation_data:
                continue
            armature.animation_data.action = action
            for track, muted in tracks:
                track.mute = muted

        if self.window:
            self.window.scene = self.original_scene
            self.window.view_layer = self.original_view_layer

    def _remove_handlers(self):
        for handler_list, callback in (
            (bpy.app.handlers.render_pre, self.pre),
            (bpy.app.handlers.render_complete, self.complete),
            (bpy.app.handlers.render_cancel, self.canceled),
        ):
            if callback in handler_list:
                handler_list.remove(callback)

    def _finish(self, context):
        if self.cleaned_up:
            return
        self.cleaned_up = True
        try:
            try:
                self._restore_original_state()
            except Exception as exc:
                self.report({'ERROR'}, f"Could not fully restore Blender state: {exc}")
        finally:
            try:
                self._remove_handlers()
            finally:
                try:
                    if self.timer:
                        context.window_manager.event_timer_remove(self.timer)
                        self.timer = None
                finally:
                    self.workspace.render_current_idx = -1
                    for window in context.window_manager.windows:
                        for area in window.screen.areas:
                            if area.type == 'VIEW_3D':
                                area.tag_redraw()

    def _preflight(self):
        errors = []
        output_paths = set()
        enabled_jobs = [job for job in self.render_list if job.enabled]
        if not enabled_jobs:
            errors.append("No render jobs are enabled.")

        for index, job in enumerate(self.render_list):
            if not job.enabled:
                continue
            if job.frame_end < job.frame_start:
                errors.append(f"Render {index + 1} has an invalid frame range.")
            if not job.output_path:
                errors.append(f"Render {index + 1} has no output directory.")
                continue

            abs_path = os.path.abspath(bpy.path.abspath(job.output_path))
            path_key = os.path.normcase(abs_path)
            if path_key in output_paths:
                errors.append(f"Multiple enabled jobs use output directory '{abs_path}'.")
            output_paths.add(path_key)

            scene = bpy.data.scenes.get(job.scene_name)
            if not scene or not scene.view_layers.get(job.view_name):
                errors.append(f"Render {index + 1} has a missing scene or view layer.")
                continue

            armature = bpy.data.objects.get(job.rig_name)
            track = (
                armature.animation_data.nla_tracks.get(job.track_name)
                if armature and armature.type == 'ARMATURE' and armature.animation_data
                else None
            )
            if not track or not track.strips:
                errors.append(f"Render {index + 1} has a missing armature or an empty NLA track.")

            if job.cam_name and job.cam_name != "NONE":
                camera = bpy.data.objects.get(job.cam_name)
                if not camera or camera.type != 'CAMERA':
                    errors.append(f"Render {index + 1} has an invalid camera.")

        if errors:
            self.report({'ERROR'}, "Render preflight failed: " + " ".join(errors[:5]))
            return False

        try:
            for job in enabled_jobs:
                os.makedirs(bpy.path.abspath(job.output_path), exist_ok=True)
        except OSError as exc:
            self.report({'ERROR'}, f"Cannot create render output directory: {exc}")
            return False

        return True

    def set_render_settings(self, context, render_data):
        scene = bpy.data.scenes.get(render_data.scene_name)
        if scene is None:
            return False

        view_layer = scene.view_layers.get(render_data.view_name)
        if view_layer is None:
            return False

        armature_obj = bpy.data.objects.get(render_data.rig_name)
        if (armature_obj is None or armature_obj.type != 'ARMATURE' or
                not armature_obj.animation_data):
            return False

        track_index = armature_obj.animation_data.nla_tracks.find(render_data.track_name)
        if track_index == -1:
            return False

        context.window.scene = scene
        context.window.view_layer = view_layer

        if render_data.collection_visibility:
            visibility = json.loads(render_data.collection_visibility)
            set_collection_visibility(visibility, view_layer)

        armature_obj.animation_data.action = None
        for track in armature_obj.animation_data.nla_tracks:
            track.mute = True
        armature_obj.animation_data.nla_tracks[track_index].mute = False

        camera = bpy.data.objects.get(render_data.cam_name)
        if camera and camera.type == 'CAMERA':
            scene.camera = camera

        scene.frame_start = render_data.frame_start
        scene.frame_end = render_data.frame_end
        scene.render.use_file_extension = True
        scene.render.filepath = os.path.join(render_data.output_path, "")
        if self.render_type == 'OPENGL':
            scene.render.image_settings.color_mode = 'RGBA'
            scene.render.image_settings.file_format = 'PNG'
        return True

    def pre(self, scene, context=None):
        if scene == self.current_scene:
            self.rendering = True

    def complete(self, scene, context=None):
        if scene != self.current_scene or not self.rendering:
            return
        self.finished_job_keys.add(self.current_job_key)
        self.workspace.render_finished_ids = json.dumps(sorted(self.finished_job_keys))
        self.index += 1
        self.workspace.render_current_idx = self.index
        self.rendering = False

        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()

    def canceled(self, scene, context=None):
        if scene == self.current_scene:
            self.stop = True
            self.rendering = False

    def _convert_to_gif(self, scene, render_data):
        addon = bpy.context.preferences.addons.get(__package__)
        if addon is None:
            raise RuntimeError("Render Sequences add-on preferences are unavailable.")

        configured_path = addon.preferences.ffmpeg_path
        ffmpeg_path = bpy.path.abspath(configured_path) if configured_path else get_ffmpeg_path()
        if not ffmpeg_path:
            raise RuntimeError(
                "FFmpeg was not found in the Blender installation. Set its executable path "
                "in the Render Sequences add-on preferences."
            )
        if configured_path and not os.path.isfile(ffmpeg_path):
            raise RuntimeError(f"Configured FFmpeg executable was not found: {ffmpeg_path}")

        output_dir = bpy.path.abspath(render_data.output_path)
        gif_root = bpy.path.abspath(self.workspace.simple_render_root_path)
        gif_dir = os.path.join(gif_root, "gifs")
        os.makedirs(gif_dir, exist_ok=True)
        input_pattern = os.path.join(output_dir, "%04d.png")
        gif_name = os.path.relpath(output_dir, gif_root)
        gif_name = gif_name.replace(os.sep, "_")
        if os.altsep:
            gif_name = gif_name.replace(os.altsep, "_")
        gif_name = gif_name.replace(":", "")
        gif_path = os.path.join(gif_dir, f"{gif_name}.gif")
        frame_rate = scene.render.fps / scene.render.fps_base
        cmd = [
            ffmpeg_path,
            '-y',
            '-framerate', f"{frame_rate:g}",
            '-start_number', str(render_data.frame_start),
            '-i', input_pattern,
            '-vf', 'split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse',
            '-loop', '0',
            gif_path,
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"FFmpeg conversion failed: {exc.stderr.strip()}") from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("FFmpeg conversion timed out after 300 seconds.") from exc

    def execute(self, context):
        self.workspace = context.workspace
        if self.workspace.render_current_idx >= 0:
            self.report({'ERROR'}, "A render queue is already running in this workspace.")
            return {'CANCELLED'}

        self.render_list = list(self.workspace.render_panel_props)
        if not self._preflight():
            return {'CANCELLED'}

        self.index = 0
        self.stop = False
        self.rendering = False
        self.cleaned_up = False
        self.timer = None
        self.current_scene = None
        self.current_job_key = None
        self._capture_original_state(context)
        try:
            output_extension = '.png' if self.render_type == 'OPENGL' else None
            self.finished_job_keys = set(get_rendered_status(self.render_list, output_extension))
        except OSError as exc:
            self.report({'ERROR'}, f"Could not inspect render output files: {exc}")
            return {'CANCELLED'}
        self.workspace.render_current_idx = 0
        self.workspace.render_finished_ids = json.dumps(sorted(self.finished_job_keys))

        try:
            bpy.app.handlers.render_pre.append(self.pre)
            bpy.app.handlers.render_complete.append(self.complete)
            bpy.app.handlers.render_cancel.append(self.canceled)
            self.timer = context.window_manager.event_timer_add(0.5, window=context.window)
            context.window_manager.modal_handler_add(self)
        except Exception as exc:
            self.report({'ERROR'}, f"Could not start render queue: {exc}")
            self._finish(context)
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'ESC':
            self.stop = True
            if not self.rendering:
                self._finish(context)
                return {'CANCELLED'}
            return {'PASS_THROUGH'}

        if event.type != 'TIMER':
            return {'PASS_THROUGH'}

        if self.stop or self.index >= len(self.render_list):
            self._finish(context)
            return {'FINISHED'}

        if self.rendering:
            return {'PASS_THROUGH'}

        render_data = self.render_list[self.index]
        if not render_data.enabled:
            self.index += 1
            self.workspace.render_current_idx = self.index
            return {'PASS_THROUGH'}

        self.workspace.render_current_idx = self.index
        self.current_job_key = render_job_key(render_data)
        if self.skip_completed and self.current_job_key in self.finished_job_keys:
            self.index += 1
            self.workspace.render_current_idx = self.index
            return {'PASS_THROUGH'}

        try:
            if not self.set_render_settings(context, render_data):
                raise RuntimeError(f"Render {self.index + 1} references missing scene, rig, or track data.")

            scene = bpy.data.scenes[render_data.scene_name]
            self.current_scene = scene
            if self.render_type == 'ANIMATION':
                result = bpy.ops.render.render('INVOKE_DEFAULT', animation=True)
                if 'CANCELLED' in result:
                    raise RuntimeError(f"Blender cancelled render {self.index + 1}.")
            else:
                self.pre(scene)
                result = bpy.ops.render.opengl(animation=True, write_still=True)
                if 'CANCELLED' in result:
                    raise RuntimeError(f"Blender cancelled viewport render {self.index + 1}.")
                addon = context.preferences.addons.get(__package__)
                if addon is None:
                    raise RuntimeError("Render Sequences add-on preferences are unavailable.")
                if addon.preferences.export_as_gif:
                    self._convert_to_gif(scene, render_data)
                self.complete(scene)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            self._finish(context)
            return {'CANCELLED'}

        return {'PASS_THROUGH'}

# --- OPERATORS ---

class RENDER_OT_StructuredNLARender(bpy.types.Operator):
    bl_idname = "render.structured_nla_render"
    bl_label = "Render Structured NLA Tracks"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        workspace = context.workspace
        if workspace.render_current_idx >= 0:
            self.report({'ERROR'}, "Cannot rebuild the queue while it is rendering.")
            return {'CANCELLED'}

        path = workspace.simple_render_root_path
        root_path = bpy.path.abspath(path)
        if not root_path or root_path == "//":
            self.report({'ERROR'}, "Please set a valid root render path first.")
            return {'CANCELLED'}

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
                track_folder_name = get_track_folder_name(track.name, target_dir)
                
                # Path Construction: (Root) -> (Body Part) -> (Track Name + Direction)
                track_folder = os.path.join(root_path, body_part, track_folder_name)
                frame_range = get_track_frame_range(track)
                if frame_range is None:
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
                prop.frame_start, prop.frame_end = frame_range
                    
                tracks_queued += 1

        if tracks_queued == 0:
            self.report({'INFO'}, "No renderable tracks with strips were found.")
            return {'CANCELLED'}

        # Invoke the existing render loop
        bpy.ops.render.render_seq_operator(
            'INVOKE_DEFAULT',
            render_type='ANIMATION',
            skip_completed=workspace.render_skip_finished
        )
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
