import bpy
import json
from .utils import *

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
        layout.prop(context.workspace, "simple_render_root_path", text="Root Path")
        layout.prop(context.workspace, "armature_structured_render", text="Armature")
        
        # Render Button
        layout.separator()
        layout.operator("render.structured_nla_render", text="Render Structured Sequences", icon='RENDER_ANIMATION')

class RENDER_PT_Panel(bpy.types.Panel):
    bl_idname = 'RENDER_PT_Panel'
    bl_label = 'Render Sequences'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'render'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        workspace = context.workspace
        properties = workspace.render_panel_props
        is_rendering = workspace.render_current_idx >= 0
        
        header = layout.row()
        header.enabled = not is_rendering
        
        header.prop(workspace, 'render_character_name')
        header.prop(workspace, "color", text="")
        header.operator("render.add_all_tracks", text="Add all tracks")
        header.operator("render.add_structured_tracks", text="Add structured sequences", icon='FILE_FOLDER')
        
        header = layout.row()
        
        if len(properties) > 0:
            header = layout.row()
            header.enabled = not is_rendering
            header.prop(workspace, 'render_enable_all')
            
            bulk_move_col = header.row(align=True)
            op_bulk_up = bulk_move_col.operator("render.move_selected_tracks", icon='TRIA_UP', text="")
            op_bulk_up.direction = 'UP'
            op_bulk_down = bulk_move_col.operator("render.move_selected_tracks", icon='TRIA_DOWN', text="")
            op_bulk_down.direction = 'DOWN'

            header.operator("render.update_track_time", text="Update Time")
            header.operator("render.duplicate_tracks", text="Duplicate")
            header.alert = True
            header.operator("render.delete_tracks", text="-Remove selected-")
            header.alert = False
            header.prop(workspace, "render_folded_all", icon='DISCLOSURE_TRI_DOWN' if workspace.render_folded_all else 'DISCLOSURE_TRI_RIGHT')

        finished_list = []
        if workspace.render_finished_ids:
            try: finished_list = json.loads(workspace.render_finished_ids)
            except (TypeError, ValueError):
                finished_list = []

        for i, prop in enumerate(properties):
            render_box = layout.box()
            render_box.enabled = not is_rendering
            header = render_box.row()
            header.prop(prop, "enabled")

            color_row = header.row(align=True)
            color_row.scale_x = 0.20
            color_row.prop(prop, "color", text="")

            move_col = header.row(align=True)
            
            up_btn = move_col.row(align=True)
            up_btn.enabled = (i > 0)
            op_up = up_btn.operator("render.move_render", icon='TRIA_UP', text="")
            op_up.index = i
            op_up.direction = 'UP'
            
            down_btn = move_col.row(align=True)
            down_btn.enabled = (i < len(properties) - 1)
            op_down = down_btn.operator("render.move_render", icon='TRIA_DOWN', text="")
            op_down.index = i
            op_down.direction = 'DOWN'

            render_text = form_render_text(self, prop)
            status_suffix = ""
            
            if workspace.render_current_idx == i: status_suffix = " (rendering)"
            elif render_job_key(prop) in finished_list: status_suffix = " (rendered)"
                
            header.label(text=f'Render {i + 1}{status_suffix}|{render_text}')
            header.prop(prop, "folded", icon='DISCLOSURE_TRI_DOWN' if prop.folded else 'DISCLOSURE_TRI_RIGHT')

            if prop.folded:
                col = render_box.column()
                r = col.row(align=True)
                r.prop(prop, "character_name")
                op = r.operator("render.copy_property", text="", icon='COPYDOWN')
                op.source_index = i
                op.property_name = "character_name"

                r_color = col.row()
                r_color.label(text="Color Tag:")
                r_color.prop(prop, "color")
                op_color = r_color.operator("render.copy_property", text="", icon='COPYDOWN')
                op_color.source_index = i
                op_color.property_name = "color"
                
                col.label(text="Scene Snapshot parameters:")
                row = col.row()
                row.operator("view3d.store_collection_visibility", text="Store Status").index=i
                row.operator("view3d.restore_collection_visibility", text="Apply to View").index=i
                if prop.collection_visibility and prop.collection_visibility != '':
                    row.alert = True
                    row.operator("view3d.clear_collection_visibility", text="Clear Collections").index=i
                    row.alert = False

                for p_name in ["scene_name", "view_name", "rig_name", "track_name", "cam_name"]:
                    r = col.row(align=True)
                    if p_name == "rig_name":
                        r.prop_search(prop, p_name, bpy.data, "objects", text="Armature")
                    elif p_name == "track_name":
                        armature = bpy.data.objects.get(prop.rig_name)
                        if armature and armature.animation_data:
                            r.prop_search(prop, p_name, armature.animation_data, "nla_tracks", text="Track")
                        else:
                            r.prop(prop, p_name, text="Track")
                    else:
                        r.prop(prop, p_name)
                    op = r.operator("render.copy_property", text="", icon='COPYDOWN')
                    op.source_index = i
                    op.property_name = p_name

                row_frames = col.row(align=True)
                row_frames.prop(prop, "frame_start")
                op_start = row_frames.operator("render.copy_property", text="", icon='COPYDOWN')
                op_start.source_index = i
                op_start.property_name = "frame_start"
                
                row_frames.prop(prop, "frame_end")
                op_end = row_frames.operator("render.copy_property", text="", icon='COPYDOWN')
                op_end.source_index = i
                op_end.property_name = "frame_end"

                r_out = col.row(align=True)
                r_out.prop(prop, "output_path")
                op_out = r_out.operator("render.copy_property", text="", icon='COPYDOWN')
                op_out.source_index = i
                op_out.property_name = "output_path"

                col.alert = True
                row = col.row()
                row.operator("render.delete_render", text="-Remove-").index=i
                row.alert = False
                row.operator("render.duplicate_render", text="duplicate").index=i 
                
        footer = layout.row()
        add_button = footer.row()
        add_button.enabled = not is_rendering
        add_button.operator('render.add_render', text="Add")
        footer.operator("render.check_status", text="Check Status", icon='FILE_REFRESH')
        skip_completed = footer.row()
        skip_completed.enabled = not is_rendering
        skip_completed.prop(workspace, "render_skip_finished", text="Skip completed")
        render_button = footer.row()
        render_button.enabled = not is_rendering
        op = render_button.operator("render.render_seq_operator", text="Render", icon='RENDER_ANIMATION')
        op.render_type = 'ANIMATION' #this should set the default render type to Animation when accessed from the panel
        op.skip_completed = workspace.render_skip_finished

#openGL Sequence Render Menu
def draw_viewport_seq_render_menu(self, context):
    self.layout.separator()
    op = self.layout.operator("render.render_seq_operator", text="Viewport Sequence Render", icon='RENDER_ANIMATION')
    op.render_type = 'OPENGL' #this should set the default render type to OpenGL when accessed from the menu

classes = (
    RENDER_PT_SimplePanel,
    RENDER_PT_Panel,
)

def register():
    for my_class in classes: bpy.utils.register_class(my_class)
    bpy.types.VIEW3D_MT_view.append(draw_viewport_seq_render_menu)

def unregister():
    bpy.types.VIEW3D_MT_view.remove(draw_viewport_seq_render_menu)
    for my_class in classes: bpy.utils.unregister_class(my_class)
            
if __name__ == '__main__':
    register()
