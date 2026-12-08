import bpy
import os
import json

# --- HELPERS ---

def get_track_folder_name(name, direction=None):
    parts = name.split('_') if name else []
    directions = [part.lower() for part in parts if part.lower() in ('up', 'down')]
    track_direction = 'up' if 'up' in directions else 'down' if 'down' in directions else direction
    clean_name = '_'.join(part for part in parts if part.lower() not in ('up', 'down'))
    if not clean_name:
        return track_direction or name
    return f"{clean_name}_{track_direction}" if track_direction else clean_name

def get_track_frame_range(track):
    if not track.strips:
        return None
    return (
        int(min(strip.frame_start_ui for strip in track.strips)),
        int(max(strip.frame_end_ui for strip in track.strips)) - 1
    )

def render_job_key(prop):
    return json.dumps(
        (
            prop.scene_name,
            prop.view_name,
            prop.rig_name,
            prop.track_name,
            prop.cam_name,
            bpy.path.abspath(prop.output_path),
            prop.frame_start,
            prop.frame_end,
            prop.collection_visibility,
        ),
        ensure_ascii=False,
        separators=(',', ':')
    )

def get_ffmpeg_path():
    """Finds the ffmpeg executable bundled within the Blender installation."""
    blender_dir = os.path.dirname(bpy.app.binary_path)
    for root, dirs, files in os.walk(blender_dir):
        for file in files:
            if file.lower() in ('ffmpeg.exe', 'ffmpeg'):
                return os.path.join(root, file)
    return None

def copy_render_props(source, target):
    """Safely copies properties, ignoring strict Enum validation errors."""
    for prop in source.bl_rna.properties:
        if prop.is_readonly or prop.identifier == 'rna_type':
            continue
        try:
            setattr(target, prop.identifier, getattr(source, prop.identifier))
        except TypeError:
            pass # Ignore if enum is uninitialized ("")

def get_collection_path(layer_collection, path=""):
    path = f"{path}/{layer_collection.collection.name}" if path else layer_collection.collection.name 
    paths = {path: layer_collection.exclude} 
    for child in layer_collection.children:
        paths.update(get_collection_path(child, path))
    return paths

def set_collection_visibility(visibility_dict, view_layer=None):
    view_layer = view_layer or bpy.context.view_layer

    def restore_visibility(layer_collection, path=""):
        path = f"{path}/{layer_collection.collection.name}" if path else layer_collection.collection.name
        if path in visibility_dict:
            layer_collection.exclude = visibility_dict[path]
        for child in layer_collection.children:
            restore_visibility(child, path)

    restore_visibility(view_layer.layer_collection)

def get_rendered_status(render_list, output_extension=None):
    finished = []
    
    for prop in render_list:
        expected = prop.frame_end - prop.frame_start + 1
        if expected <= 0: continue
            
        abs_path = bpy.path.abspath(prop.output_path)
        if not os.path.isdir(abs_path):
            continue

        scene = bpy.data.scenes.get(prop.scene_name)
        extension = output_extension or (scene.render.file_extension if scene else "")
        if extension and not extension.startswith('.'):
            extension = f".{extension}"
        extensions = (extension,) if extension else (
            '.png', '.jpg', '.jpeg', '.exr', '.bmp', '.tif', '.tiff', '.tga'
        )

        frames_exist = True
        for frame in range(prop.frame_start, prop.frame_end + 1):
            frame_name = f"{frame:04d}"
            if not any(
                os.path.isfile(path) and os.path.getsize(path) > 0
                for path in (os.path.join(abs_path, frame_name + ext) for ext in extensions)
            ):
                frames_exist = False
                break

        if frames_exist:
            finished.append(render_job_key(prop))
            
    return finished

def form_render_text(self, property):
    output = ""
    match property.character_name:
        case '': pass
        case 'scene': output += f"{property.scene_name}\\"
        case 'view_layer': output += f"{property.view_name}\\"
        case _: output += f"{property.character_name}"
            
    if property.track_name:
        folder_name = os.path.basename(os.path.normpath(bpy.path.abspath(property.output_path)))
        output += f"|{folder_name or get_track_folder_name(property.track_name)}"
        
    return output