import bpy
import os

# --- HELPERS ---

def clean_track_name(name):
    """Removes _down, _up, down_, up_ from track names"""
    n = name.lower()
    n = n.replace('_down_', '_').replace('_up_', '_')
    if n.startswith('down_'): n = n[5:]
    if n.startswith('up_'): n = n[3:]
    if n.endswith('_down'): n = n[:-5]
    if n.endswith('_up'): n = n[:-3]
    if not n or n in ('up', 'down'):
        return name 
    return n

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

def set_collection_visibility(visibility_dict):
    def restore_visibility(layer_collection, path=""):
        path = f"{path}/{layer_collection.collection.name}" if path else layer_collection.collection.name
        if path in visibility_dict:
            layer_collection.exclude = visibility_dict[path]
        for child in layer_collection.children:
            restore_visibility(child, path)

    restore_visibility(bpy.context.view_layer.layer_collection)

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

def form_render_text(self, property):
    output = ""
    match property.character_name:
        case '': pass
        case 'scene': output += f"{property.scene_name}\\"
        case 'view_layer': output += f"{property.view_name}\\"
        case _: output += f"{property.character_name}"
            
    if property.track_name and property.track_name != "NONE":
        track_separated = property.track_name.split('_')
        cleaned_name = '_'.join([part for part in track_separated if part not in ['up', 'down']])
        output += f"|{cleaned_name}"
        
    name_parts = property.output_path.split('\\') if property.output_path else []
    if 'up' in name_parts: output += "|up"
    elif 'down' in name_parts: output += "|down"
        
    return output