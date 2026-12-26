# -*- coding: utf-8 -*-
"""Sculpt Studio Light 5.1.

A self-contained Blender 5.1 add-on and command-line renderer for a
2 m-normalised sculpture in a seamless 15 m cyclorama.

The script deliberately finds and connects shader nodes by their stable
``bl_idname`` and socket identifiers.  Display names such as the default
"Ambient Occlusion" label are never used, so localised Blender UIs work.
"""

bl_info = {
    "name": "雕塑三点光灰模样片棚 (Blender 5.1)",
    "author": "NGAAAA-YU (AI-assisted)",
    "version": (1, 1, 0),
    "blender": (5, 1, 0),
    "location": "3D 视口 > 右侧栏(N) > 雕塑样片棚",
    "description": "15 米无缝雕塑影棚、AO 灰模/素瓷/暖陶土材质与四机位批量样片导出",
    "doc_url": "https://github.com/NGAAAA-YU/blender-sculpt-studio-light",
    "category": "Lighting",
}

import argparse
import math
import os
import re
import sys

import bpy
from mathutils import Matrix, Vector


ADDON_ID = "sculpt_studio_light_51"
OWNER_PROP = "_ssl51_owner"
ROLE_PROP = "_ssl51_role"
KEY_PROP = "_ssl51_key"

DEFAULT_OUTPUT_DIR = (
    os.path.join(os.path.expanduser("~"), "SculptStudioRenders") + os.sep
)

FLOOR_RADIUS = 12.0
COVE_RADIUS = 3.0
OUTER_RADIUS = FLOOR_RADIUS + COVE_RADIUS
WALL_HEIGHT = 9.0
TARGET_HEIGHT = 2.0
GROUND_CLEARANCE = 0.001
CAMERA_LENS = 70.0
CAMERA_SENSOR_WIDTH = 36.0
CAMERA_HARD_LIMIT = 13.25
TARGET_CENTER = (0.0, 0.0, 1.015)

VIEWS = {
    "HERO45": {
        "label": "45°主图",
        "azimuth_degrees": -128.0,
        "filename_suffix": "01_Hero45",
    },
    "FRONT": {
        "label": "正面",
        "azimuth_degrees": -90.0,
        "filename_suffix": "02_Front",
    },
    "SIDE": {
        "label": "侧面",
        "azimuth_degrees": 0.0,
        "filename_suffix": "03_Side",
    },
    "BACK45": {
        "label": "背45°",
        "azimuth_degrees": 52.0,
        "filename_suffix": "04_Back45",
    },
}
CAMERA_AZIMUTH_DEGREES = VIEWS["HERO45"]["azimuth_degrees"]

ASPECTS = {
    "PORTRAIT_4_5": {
        "label": "小红书 / 作品集 4:5 (1080×1350)",
        "resolution": (1080, 1350),
        "slug": "portrait_4_5",
    },
    "SQUARE_1_1": {
        "label": "闲鱼首图 1:1 (1440×1440)",
        "resolution": (1440, 1440),
        "slug": "square_1_1",
    },
    "LANDSCAPE_16_9": {
        "label": "作品集横板 16:9 (1920×1080)",
        "resolution": (1920, 1080),
        "slug": "landscape_16_9",
    },
}

PRESETS = {
    "CLAY_GRAY": {
        "label": "经典雕塑灰模",
        "base": (0.30, 0.31, 0.30),
        "crevice": (0.045, 0.053, 0.054),
        "roughness": 0.67,
        "specular": 0.29,
        "coat": 0.0,
        "subsurface": 0.0,
        "ao_distance": 0.58,
    },
    "PORCELAIN_MATTE": {
        "label": "景德镇素瓷白胚",
        "base": (0.78, 0.735, 0.665),
        "crevice": (0.24, 0.21, 0.17),
        "roughness": 0.43,
        "specular": 0.38,
        "coat": 0.08,
        "subsurface": 0.035,
        "ao_distance": 0.40,
    },
    "TERRACOTTA": {
        "label": "复古暖陶土",
        "base": (0.53, 0.205, 0.095),
        "crevice": (0.105, 0.028, 0.014),
        "roughness": 0.73,
        "specular": 0.25,
        "coat": 0.0,
        "subsurface": 0.0,
        "ao_distance": 0.48,
    },
    "KEEP_ORIGINAL": {"label": "保留模型原材质"},
}

ENGINES = {
    "CYCLES": {"label": "Cycles 路径追踪"},
    "EEVEE": {"label": "EEVEE 实时渲染"},
}


def _owned(id_block, role=None):
    """Return whether an ID block belongs to this add-on."""
    if id_block is None or id_block.get(OWNER_PROP) != ADDON_ID:
        return False
    return role is None or id_block.get(ROLE_PROP) == role


def _tag(id_block, role):
    id_block[OWNER_PROP] = ADDON_ID
    id_block[ROLE_PROP] = role
    return id_block


def _socket(sockets, identifier):
    """Find a socket by its stable identifier, never by its UI label."""
    for candidate in sockets:
        if candidate.identifier == identifier:
            return candidate
    raise KeyError("Socket identifier not found: %s" % identifier)


def _node(node_tree, bl_idname, name=None):
    node = node_tree.nodes.new(bl_idname)
    if name:
        node.name = name
    return node


def _set_value(node, identifier, value):
    _socket(node.inputs, identifier).default_value = value


def _generated_material(key, display_name):
    for material in bpy.data.materials:
        if _owned(material) and material.get(KEY_PROP) == key:
            return material
    material = bpy.data.materials.new(display_name)
    _tag(material, "material")
    material[KEY_PROP] = key
    return material


def _new_node_tree(material):
    tree = material.node_tree
    # Blender 5.1 materials are node-based on creation.  The legacy setter is
    # only a fallback for older files that still have a non-node material.
    if tree is None:
        material.use_nodes = True
        tree = material.node_tree
    tree.nodes.clear()
    return tree


def _principled_surface(tree, color, roughness, specular, coat=0.0, subsurface=0.0):
    shader = _node(tree, "ShaderNodeBsdfPrincipled", "SSL51_Surface")
    output = _node(tree, "ShaderNodeOutputMaterial", "SSL51_MaterialOutput")
    _set_value(shader, "Base Color", (*color, 1.0))
    _set_value(shader, "Roughness", roughness)
    _set_value(shader, "Specular IOR Level", specular)
    if coat:
        _set_value(shader, "Coat Weight", coat)
        _set_value(shader, "Coat Roughness", 0.36)
    if subsurface:
        _set_value(shader, "Subsurface Weight", subsurface)
        _set_value(shader, "Subsurface Scale", 0.055)
    tree.links.new(shader.outputs[0], output.inputs[0])
    return shader


def _build_cyclorama_material():
    material = _generated_material("CYCLORAMA", "SSL51_Cyclorama")
    tree = _new_node_tree(material)
    color = (0.028, 0.033, 0.040)
    _principled_surface(tree, color, 0.91, 0.12)
    material.diffuse_color = (*color, 1.0)
    material.roughness = 0.91
    return material


def _build_cavity_material(preset):
    spec = PRESETS[preset]
    material = _generated_material(preset, "SSL51_%s" % preset)
    tree = _new_node_tree(material)

    # AO -> val-to-RGB ramp -> Mix.  All lookups use bl_idname/socket IDs.
    ao = _node(tree, "ShaderNodeAmbientOcclusion", "SSL51_AO")
    ao.samples = 16
    ao.inside = False
    ao.only_local = True
    _set_value(ao, "Distance", spec["ao_distance"])
    _set_value(ao, "Color", (1.0, 1.0, 1.0, 1.0))

    ramp = _node(tree, "ShaderNodeValToRGB", "SSL51_CavityRamp")
    ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = 0.84
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    crevice = _node(tree, "ShaderNodeRGB", "SSL51_CreviceColor")
    crevice.outputs[0].default_value = (*spec["crevice"], 1.0)
    base = _node(tree, "ShaderNodeRGB", "SSL51_BaseColor")
    base.outputs[0].default_value = (*spec["base"], 1.0)

    mix = _node(tree, "ShaderNodeMix", "SSL51_CavityMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mix.clamp_factor = True

    tree.links.new(_socket(ao.outputs, "AO"), _socket(ramp.inputs, "Fac"))
    tree.links.new(
        _socket(ramp.outputs, "Color"), _socket(mix.inputs, "Factor_Float")
    )
    tree.links.new(crevice.outputs[0], _socket(mix.inputs, "A_Color"))
    tree.links.new(base.outputs[0], _socket(mix.inputs, "B_Color"))

    shader = _principled_surface(
        tree,
        spec["base"],
        spec["roughness"],
        spec["specular"],
        spec["coat"],
        spec["subsurface"],
    )
    tree.links.new(_socket(mix.outputs, "Result_Color"), _socket(shader.inputs, "Base Color"))
    material.diffuse_color = (*spec["base"], 1.0)
    material.roughness = spec["roughness"]
    return material


def apply_material_preset(objects, preset="CLAY_GRAY"):
    """Apply a cavity preset to non-fixture mesh objects.

    KEEP_ORIGINAL returns before creating or assigning any material, so both
    slot order and datablock references remain untouched.
    """
    if preset not in PRESETS:
        raise ValueError("Unknown preset: %s" % preset)
    meshes = [obj for obj in objects if obj and obj.type == "MESH" and not _owned(obj, "studio")]
    if preset == "KEEP_ORIGINAL":
        return []

    material = _build_cavity_material(preset)
    for obj in meshes:
        data = obj.data
        if data.users > 1:
            data = data.copy()
            obj.data = data
        data.materials.clear()
        data.materials.append(material)
        for polygon in data.polygons:
            polygon.material_index = 0
    return meshes


def _collection(role, preferred_name):
    for collection in bpy.data.collections:
        if _owned(collection, role):
            return collection
    collection = bpy.data.collections.new(preferred_name)
    _tag(collection, role)
    bpy.context.scene.collection.children.link(collection)
    return collection


def _studio_collection():
    return _collection("studio_collection", "SSL51_STUDIO")


def _subject_collection():
    return _collection("subject_collection", "SSL51_SUBJECT")


def _remove_owned_objects(roles):
    roles = set(roles)
    for obj in list(bpy.data.objects):
        if _owned(obj) and obj.get(ROLE_PROP) in roles:
            bpy.data.objects.remove(obj, do_unlink=True)


def _remove_owned_subjects():
    _remove_owned_objects({"subject_auto", "subject_import"})


def _link_only(obj, collection):
    for user_collection in list(obj.users_collection):
        user_collection.objects.unlink(obj)
    collection.objects.link(obj)


def _point_at(obj, target):
    direction = Vector(target) - obj.location
    if direction.length_squared == 0.0:
        return
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _configure_world():
    world = None
    for candidate in bpy.data.worlds:
        if _owned(candidate, "world"):
            world = candidate
            break
    if world is None:
        world = bpy.data.worlds.new("SSL51_StudioWorld")
        _tag(world, "world")
    tree = world.node_tree
    # As with materials, avoid the 6.0-deprecated setter on a 5.1 node world.
    if tree is None:
        world.use_nodes = True
        tree = world.node_tree
    tree.nodes.clear()
    background = _node(tree, "ShaderNodeBackground", "SSL51_WorldBackground")
    output = _node(tree, "ShaderNodeOutputWorld", "SSL51_WorldOutput")
    _set_value(background, "Color", (0.012, 0.017, 0.025, 1.0))
    _set_value(background, "Strength", 0.18)
    tree.links.new(background.outputs[0], output.inputs[0])
    bpy.context.scene.world = world
    return world


def _build_cyclorama(collection):
    # A revolved profile: flat floor to 12 m, quarter-circle cove with a 3 m
    # radius, then a vertical wall from z=3 m to z=9 m at radius 15 m.
    radii = [1.5, 3.0, 4.5, 6.0, 7.5, 9.0, 10.25, 11.25, FLOOR_RADIUS]
    profile = [(radius, 0.0) for radius in radii]
    for index in range(1, 7):
        angle = math.radians(15.0 * index)
        profile.append(
            (
                FLOOR_RADIUS + COVE_RADIUS * math.sin(angle),
                COVE_RADIUS * (1.0 - math.cos(angle)),
            )
        )
    profile.extend(
        [
            (OUTER_RADIUS, 4.25),
            (OUTER_RADIUS, 5.5),
            (OUTER_RADIUS, 6.75),
            (OUTER_RADIUS, 8.1),
            (OUTER_RADIUS, WALL_HEIGHT),
        ]
    )

    segments = 96
    vertices = [(0.0, 0.0, 0.0)]
    rings = []
    for radius, height in profile:
        ring = []
        for index in range(segments):
            angle = 2.0 * math.pi * index / segments
            ring.append(len(vertices))
            vertices.append(
                (radius * math.cos(angle), radius * math.sin(angle), height)
            )
        rings.append(ring)

    faces = []
    first_ring = rings[0]
    for index in range(segments):
        faces.append(
            (0, first_ring[index], first_ring[(index + 1) % segments])
        )
    for inner, outer in zip(rings[:-1], rings[1:]):
        for index in range(segments):
            next_index = (index + 1) % segments
            faces.append(
                (inner[index], outer[index], outer[next_index], inner[next_index])
            )

    mesh = bpy.data.meshes.new("SSL51_CycloramaMesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    material = _build_cyclorama_material()
    mesh.materials.append(material)

    obj = bpy.data.objects.new("SSL51_Cyclorama", mesh)
    _tag(obj, "studio")
    obj[KEY_PROP] = "cyclorama"
    obj["floor_radius_m"] = FLOOR_RADIUS
    obj["cove_radius_m"] = COVE_RADIUS
    obj["outer_radius_m"] = OUTER_RADIUS
    obj["wall_height_m"] = WALL_HEIGHT
    obj["surface_profile"] = "flat 12m / quarter-circle cove 3m / wall at 15m radius to 9m"
    collection.objects.link(obj)
    return obj


def _build_camera(collection):
    data = bpy.data.cameras.new("SSL51_CameraData")
    data.lens = CAMERA_LENS
    data.sensor_width = CAMERA_SENSOR_WIDTH
    data.sensor_fit = "AUTO"
    data.clip_start = 0.05
    data.clip_end = 100.0
    obj = bpy.data.objects.new("SSL51_Camera", data)
    _tag(obj, "studio")
    obj[KEY_PROP] = "camera"
    collection.objects.link(obj)
    return obj


def _area_light(collection, key, name, position, energy, color, size, size_y, spread_deg):
    data = bpy.data.lights.new(name + "Data", "AREA")
    data.shape = "RECTANGLE"
    data.energy = energy
    data.color = color
    data.size = size
    data.size_y = size_y
    data.spread = math.radians(spread_deg)
    data.use_shadow = True
    obj = bpy.data.objects.new(name, data)
    _tag(obj, "studio")
    obj[KEY_PROP] = key
    obj["base_energy_w"] = energy
    obj["normalised_target_height_m"] = TARGET_HEIGHT
    obj.location = position
    collection.objects.link(obj)
    _point_at(obj, (0.0, 0.0, 1.02))
    return obj


def _build_lights(collection):
    # Wattages are tuned for a 2 m target, a 70 mm lens, AgX and the finite
    # 15 m studio.  Each fixture body and emitting rectangle stays inside the
    # r=15 m, z=9 m envelope.
    lights = [
        _area_light(
            collection,
            "key",
            "SSL51_Key",
            (-4.4, -4.3, 5.4),
            520.0,
            (1.0, 0.88, 0.78),
            3.6,
            2.9,
            76.0,
        ),
        _area_light(
            collection,
            "fill",
            "SSL51_Fill",
            (5.1, -3.2, 3.3),
            115.0,
            (0.70, 0.84, 1.0),
            4.6,
            3.6,
            105.0,
        ),
        _area_light(
            collection,
            "rim",
            "SSL51_Rim",
            (4.1, 4.9, 5.1),
            460.0,
            (0.76, 0.89, 1.0),
            3.0,
            2.0,
            64.0,
        ),
        _area_light(
            collection,
            "top_rim",
            "SSL51_TopRim",
            (-0.35, 4.4, 6.2),
            240.0,
            (1.0, 0.92, 0.82),
            3.2,
            2.1,
            72.0,
        ),
    ]
    return lights


def build_studio(scene=None):
    """Safely rebuild only objects tagged as Sculpt Studio fixtures."""
    scene = scene or bpy.context.scene
    _remove_owned_objects({"studio"})
    collection = _studio_collection()
    _configure_world()
    cyclorama = _build_cyclorama(collection)
    camera = _build_camera(collection)
    lights = _build_lights(collection)
    scene.camera = camera
    collection["floor_radius_m"] = FLOOR_RADIUS
    collection["cove_radius_m"] = COVE_RADIUS
    collection["outer_radius_m"] = OUTER_RADIUS
    collection["wall_height_m"] = WALL_HEIGHT
    collection["target_height_m"] = TARGET_HEIGHT
    return {
        "collection": collection,
        "cyclorama": cyclorama,
        "camera": camera,
        "lights": lights,
    }


def _normalise_subject(meshes, target_height=TARGET_HEIGHT):
    meshes = [obj for obj in meshes if obj and obj.type == "MESH"]
    if not meshes:
        raise ValueError("No mesh objects were found for the sculpture subject")
    bpy.context.view_layer.update()
    minimum = Vector((float("inf"), float("inf"), float("inf")))
    maximum = Vector((float("-inf"), float("-inf"), float("-inf")))
    for obj in meshes:
        for corner in obj.bound_box:
            world_corner = obj.matrix_world @ Vector(corner)
            minimum.x = min(minimum.x, world_corner.x)
            minimum.y = min(minimum.y, world_corner.y)
            minimum.z = min(minimum.z, world_corner.z)
            maximum.x = max(maximum.x, world_corner.x)
            maximum.y = max(maximum.y, world_corner.y)
            maximum.z = max(maximum.z, world_corner.z)
    width = maximum.x - minimum.x
    depth = maximum.y - minimum.y
    height = maximum.z - minimum.z
    if height <= 1.0e-8:
        raise ValueError("The sculpture subject has zero height")
    max_horiz = max(width, depth, 1.0e-8)
    factor = min(float(target_height) / height, 2.05 / max_horiz)
    actual_height = height * factor
    pivot = Vector(
        (
            (minimum.x + maximum.x) * 0.5,
            (minimum.y + maximum.y) * 0.5,
            minimum.z,
        )
    )
    normalise_matrix = (
        Matrix.Translation(Vector((0.0, 0.0, GROUND_CLEARANCE)))
        @ Matrix.Diagonal((factor, factor, factor, 1.0))
        @ Matrix.Translation(-pivot)
    )
    for obj in meshes:
        obj.matrix_world = normalise_matrix @ obj.matrix_world
    bpy.context.view_layer.update()
    for obj in meshes:
        obj["normalised_height_m"] = float(actual_height)
    return meshes


def _set_smooth_shading(meshes, smooth=True):
    for obj in meshes:
        if obj is None or obj.type != "MESH":
            continue
        polygons = obj.data.polygons
        polygons.foreach_set("use_smooth", [smooth] * len(polygons))
        obj.data.update()


def _create_suzanne(normalise=True, auto_smooth=True):
    subject_collection = _subject_collection()
    bpy.ops.mesh.primitive_monkey_add(align="WORLD", location=(0.0, 0.0, 0.0))
    obj = bpy.context.active_object
    obj.name = "SSL51_Suzanne"
    _tag(obj, "subject_auto")
    obj[KEY_PROP] = "suzanne"
    _link_only(obj, subject_collection)

    modifier = obj.modifiers.new(name="SSL51_Subdivision", type="SUBSURF")
    modifier.subdivision_type = "CATMULL_CLARK"
    modifier.levels = 3
    modifier.render_levels = 3
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    if auto_smooth:
        _set_smooth_shading([obj])
    if normalise:
        return _normalise_subject([obj])
    return [obj]


def _resolve_path(path, fallback=""):
    raw = str(path or "").strip() or str(fallback or "").strip()
    if not raw:
        return ""
    expanded = bpy.path.abspath(raw)
    return os.path.abspath(os.path.expanduser(expanded))


def _import_obj(filepath, normalise=True):
    path = _resolve_path(filepath)
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("找不到模型文件：%s" % (path or filepath))
    ext = os.path.splitext(path)[1].lower()
    if ext in (".zpr", ".ztl"):
        raise ValueError("Blender 不能直接导入 ZBrush 的 %s，请先在 ZBrush 右上角 Tool > Export 导出 .obj 再选！" % ext)
    if ext not in (".obj", ".fbx", ".stl"):
        raise ValueError("仅支持 .obj / .fbx / .stl 模型文件，当前为：%s" % ext)

    previous_objects = set(bpy.data.objects)
    previous_collections = set(bpy.data.collections)
    if ext == ".obj":
        result = bpy.ops.wm.obj_import(
            filepath=path,
            forward_axis="NEGATIVE_Z",
            up_axis="Y",
            global_scale=1.0,
            use_split_objects=False,
            use_split_groups=False,
            import_vertex_groups=True,
            validate_meshes=True,
        )
    elif ext == ".stl":
        result = bpy.ops.wm.stl_import(filepath=path)
    else:
        result = bpy.ops.import_scene.fbx(filepath=path)
    if "FINISHED" not in result:
        raise RuntimeError("Blender 无法导入模型：%s" % path)

    imported = [obj for obj in bpy.data.objects if obj not in previous_objects]
    meshes = [obj for obj in imported if obj.type == "MESH"]
    if not meshes:
        raise ValueError("OBJ import produced no mesh: %s" % path)
    subject_collection = _subject_collection()
    for obj in imported:
        _tag(obj, "subject_import")
        _link_only(obj, subject_collection)

    # Remove only empty helper collections created by this import operation.
    for collection in list(bpy.data.collections):
        if collection in previous_collections or _owned(collection):
            continue
        if len(collection.objects) == 0 and len(collection.children) == 0:
            bpy.data.collections.remove(collection)

    for obj in meshes:
        obj[KEY_PROP] = "external_obj"
        obj["source_obj_path"] = path
    return _normalise_subject(meshes) if normalise else meshes


def _camera_distance(aspect):
    """Compute a 3/4 camera distance that fits the 2 m target in one aspect."""
    info = ASPECTS[aspect]
    width_px, height_px = info["resolution"]
    aspect_ratio = float(width_px) / float(height_px)
    if aspect_ratio >= 1.0:
        sensor_x = CAMERA_SENSOR_WIDTH
        sensor_y = CAMERA_SENSOR_WIDTH / aspect_ratio
    else:
        sensor_y = CAMERA_SENSOR_WIDTH
        sensor_x = CAMERA_SENSOR_WIDTH * aspect_ratio
    half_fov_x = math.atan(sensor_x / (2.0 * CAMERA_LENS))
    half_fov_y = math.atan(sensor_y / (2.0 * CAMERA_LENS))
    required_width = 2.55
    required_height = 2.65
    horizontal_distance = max(
        required_width / (2.0 * math.tan(half_fov_x)),
        required_height / (2.0 * math.tan(half_fov_y)),
    )
    # Add subject depth so that its near and far surfaces stay in frame.
    distance = min(CAMERA_HARD_LIMIT, horizontal_distance + 0.35)
    return max(5.2, distance)


def configure_camera(scene, aspect, view="HERO45"):
    if aspect not in ASPECTS:
        raise ValueError("Unknown aspect: %s" % aspect)
    if view not in VIEWS:
        raise ValueError("Unknown view: %s" % view)
    camera = scene.camera
    if camera is None or not _owned(camera, "studio"):
        camera = next(
            (obj for obj in bpy.data.objects if _owned(obj, "studio") and obj.type == "CAMERA"),
            None,
        )
    if camera is None:
        raise RuntimeError("Sculpt Studio camera is missing; call build_studio() first")
    scene.camera = camera

    target = Vector(TARGET_CENTER)
    distance = _camera_distance(aspect)
    azimuth = math.radians(VIEWS[view]["azimuth_degrees"])
    camera_height = 1.58 + 0.045 * distance
    camera.location = Vector(
        (
            target.x + distance * math.cos(azimuth),
            target.y + distance * math.sin(azimuth),
            camera_height,
        )
    )
    _point_at(camera, target)
    camera.data.lens = CAMERA_LENS
    camera.data.sensor_width = CAMERA_SENSOR_WIDTH
    camera.data.sensor_fit = "AUTO"
    camera.data.dof.use_dof = False
    camera["framing_aspect"] = aspect
    camera["active_view"] = view
    camera["azimuth_degrees"] = VIEWS[view]["azimuth_degrees"]
    camera["normalised_target_height_m"] = TARGET_HEIGHT
    camera["horizontal_distance_m"] = float(distance)
    camera["target_distance_m"] = float((camera.location - target).length)

    width_px, height_px = ASPECTS[aspect]["resolution"]
    scene.render.resolution_x = width_px
    scene.render.resolution_y = height_px
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = 1.0
    scene.render.pixel_aspect_y = 1.0
    return camera


def _configure_color_management(scene):
    scene.display_settings.display_device = "sRGB"
    for transform in ("AgX", "Filmic", "Standard"):
        try:
            scene.view_settings.view_transform = transform
            break
        except TypeError:
            continue
    for look in ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - Medium Low Contrast"):
        try:
            scene.view_settings.look = look
            break
        except TypeError:
            continue
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def _configure_render(scene, engine, samples):
    if engine not in ENGINES:
        raise ValueError("Unknown engine: %s" % engine)
    if engine == "CYCLES":
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        try:
            cp = bpy.context.preferences.addons["cycles"].preferences
        except (AttributeError, KeyError):
            cp = None
        if cp is not None:
            for backend in ("OPTIX", "CUDA"):
                try:
                    cp.compute_device_type = backend
                    cp.refresh_devices()
                    found_gpu = False
                    for device in cp.devices:
                        use_gpu = device.type == backend
                        device.use = use_gpu
                        if use_gpu:
                            found_gpu = True
                    if found_gpu:
                        scene.cycles.device = "GPU"
                        break
                except Exception:
                    continue
        scene.cycles.samples = int(samples)
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.035
        scene.cycles.use_denoising = True
        try:
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        except TypeError:
            pass
        scene.cycles.max_bounces = 7
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 3
        scene.cycles.transmission_bounces = 3
        scene.cycles.transparent_max_bounces = 4
    else:
        # Blender 5.1 exposes EEVEE under this engine identifier.
        scene.render.engine = "BLENDER_EEVEE"
        if hasattr(scene, "eevee"):
            eevee = scene.eevee
            for attribute in ("taa_render_samples", "taa_samples"):
                if hasattr(eevee, attribute):
                    setattr(eevee, attribute, int(samples))
                    break

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 28
    scene.render.film_transparent = False
    scene.render.use_file_extension = True
    _configure_color_management(scene)


def _sanitise_file_prefix(name):
    prefix = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name).strip())
    prefix = re.sub(r"\s+", " ", prefix).strip().rstrip(". ")
    if not prefix:
        return "sculpt"
    windows_reserved = {
        "CON", "PRN", "AUX", "NUL",
        "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
        "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
    }
    if prefix.upper() in windows_reserved:
        return prefix + "_sculpt"
    return prefix


def _output_file_prefix(file_prefix, subjects):
    requested = str(file_prefix).strip()
    source_name = requested or (subjects[0].name if subjects else "sculpt")
    return _sanitise_file_prefix(source_name)


def _render_to_path(scene, path):
    path = os.path.abspath(path)
    scene.render.filepath = path
    result = bpy.ops.render.render(write_still=True)
    if "FINISHED" not in result or not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise RuntimeError("Render did not produce a non-empty PNG: %s" % path)
    print("SCULPT_STUDIO_PNG: %s" % path, flush=True)
    return path


def _render_paths(
    scene,
    subject_objects,
    output_dir,
    preset,
    samples,
    aspects,
    engine,
    view="HERO45",
):
    output_dir = _resolve_path(output_dir, DEFAULT_OUTPUT_DIR)
    os.makedirs(output_dir, exist_ok=True)
    _configure_render(scene, engine, samples)
    paths = []
    for aspect in aspects:
        configure_camera(scene, aspect, view)
        # A filename tied to the requested aspect makes render_all deterministic.
        aspect_info = ASPECTS[aspect]
        preset_slug = preset.lower()
        filename = "sculpt_%s_%s.png" % (preset_slug, aspect_info["slug"])
        paths.append(_render_to_path(scene, os.path.join(output_dir, filename)))
    return paths


def _render_four_views(
    scene,
    subjects,
    output_dir,
    samples,
    aspect,
    engine,
    file_prefix="",
):
    if aspect not in ASPECTS:
        raise ValueError("Unknown aspect: %s" % aspect)
    output_dir = _resolve_path(output_dir, DEFAULT_OUTPUT_DIR)
    os.makedirs(output_dir, exist_ok=True)
    _configure_render(scene, engine, samples)
    prefix = _output_file_prefix(file_prefix, subjects)
    paths = []
    try:
        for view, info in VIEWS.items():
            configure_camera(scene, aspect, view)
            filename = "%s_%s.png" % (prefix, info["filename_suffix"])
            paths.append(_render_to_path(scene, os.path.join(output_dir, filename)))
    finally:
        configure_camera(scene, aspect, "HERO45")
    return paths


def run_cli_smoke_test(
    output_dir,
    obj_path="",
    preset="CLAY_GRAY",
    samples=24,
    aspect="PORTRAIT_4_5",
    engine="CYCLES",
    view="HERO45",
    render_four_views=False,
    file_prefix="",
):
    """Build the studio and render Suzanne or an external OBJ.

    Every generated image path is printed as an absolute POSIX/Windows path
    with the ``SCULPT_STUDIO_PNG:`` prefix and returned as a list.
    """
    if preset not in PRESETS:
        raise ValueError("Unknown preset: %s" % preset)
    if aspect not in ASPECTS:
        raise ValueError("Unknown aspect: %s" % aspect)
    if engine not in ENGINES:
        raise ValueError("Unknown engine: %s" % engine)
    if view not in VIEWS:
        raise ValueError("Unknown view: %s" % view)

    scene = bpy.context.scene
    # A fresh Blender startup contains an unowned cube/camera/light.  Keep
    # untouched user objects intact, but exclude them only while the
    # self-contained CLI render is running.
    temporarily_hidden = [
        obj for obj in scene.objects if not _owned(obj) and not obj.hide_render
    ]
    for obj in temporarily_hidden:
        obj.hide_render = True
    try:
        _remove_owned_subjects()
        build_studio(scene)
        subject_objects = _import_obj(obj_path) if obj_path else _create_suzanne()
        _set_smooth_shading(subject_objects)
        apply_material_preset(subject_objects, preset)

        if render_four_views:
            return _render_four_views(
                scene,
                subject_objects,
                output_dir,
                samples,
                aspect,
                engine,
                file_prefix=file_prefix,
            )
        return _render_paths(
            scene,
            subject_objects,
            output_dir,
            preset,
            samples,
            [aspect],
            engine,
            view=view,
        )
    finally:
        for obj in temporarily_hidden:
            try:
                obj.hide_render = False
            except ReferenceError:
                pass


def _hide_startup_defaults(scene, keep_objects=()):
    keep_set = set(keep_objects or ())
    other_meshes = [
        obj
        for obj in scene.objects
        if obj.type == "MESH"
        and not _owned(obj, "studio")
        and obj.name != "Cube"
        and not obj.hide_render
    ]
    for obj in scene.objects:
        if _owned(obj) or obj in keep_set:
            continue
        if obj.type == "LIGHT" and obj.name in ("Light", "Point", "Sun", "Lamp"):
            obj.hide_viewport = True
            obj.hide_render = True
        elif obj.type == "MESH" and obj.name == "Cube" and (other_meshes or keep_set):
            obj.hide_viewport = True
            obj.hide_render = True
            try:
                obj.select_set(False)
            except RuntimeError:
                pass


def _ensure_gui_subjects(context, settings):
    resolved_obj = _resolve_path(settings.obj_path) if str(settings.obj_path).strip() else ""
    if resolved_obj:
        existing_owned = [
            obj
            for obj in _subject_collection().objects
            if obj.type == "MESH" and obj.get("source_obj_path") == resolved_obj
        ]
        if existing_owned:
            _hide_startup_defaults(context.scene, keep_objects=existing_owned)
            return existing_owned
        _remove_owned_subjects()
        subjects = _import_obj(resolved_obj, normalise=settings.auto_normalise)
        if settings.auto_smooth:
            _set_smooth_shading(subjects)
        _hide_startup_defaults(context.scene, keep_objects=subjects)
        return subjects
    subjects = _selected_subjects()
    if subjects:
        _hide_startup_defaults(context.scene, keep_objects=subjects)
    return subjects


def _selected_subjects(include_scene_fallback=True):
    selected = [
        obj
        for obj in bpy.context.selected_objects
        if obj.type == "MESH" and not _owned(obj, "studio") and not obj.hide_render
    ]
    non_cube_selected = [obj for obj in selected if obj.name != "Cube"]
    if non_cube_selected:
        return non_cube_selected
    collection = _subject_collection()
    owned_subjects = [
        obj for obj in collection.objects if obj.type == "MESH" and not _owned(obj, "studio") and not obj.hide_render
    ]
    if owned_subjects:
        return owned_subjects
    if include_scene_fallback:
        scene_meshes = [
            obj
            for obj in bpy.context.scene.objects
            if obj.type == "MESH" and not _owned(obj, "studio") and not obj.hide_render
        ]
        non_cube_scene = [obj for obj in scene_meshes if obj.name != "Cube"]
        return non_cube_scene or selected or scene_meshes
    return selected


def _update_active_view(self, context):
    scene = getattr(context, "scene", None)
    if scene is None:
        return
    try:
        configure_camera(scene, self.aspect, self.active_view)
    except (RuntimeError, ValueError):
        pass


class SSL51_SceneSettings(bpy.types.PropertyGroup):
    output_dir: bpy.props.StringProperty(
        name="导出目录",
        description="样片 PNG 的保存目录",
        subtype="DIR_PATH",
        default=DEFAULT_OUTPUT_DIR,
    )
    obj_path: bpy.props.StringProperty(
        name="外部 OBJ 文件",
        description="留空时自动创建 Suzanne 作为雕塑目标",
        subtype="FILE_PATH",
        default="",
    )
    preset: bpy.props.EnumProperty(
        name="材质预设",
        items=[
            ("CLAY_GRAY", "经典雕塑灰模", "带凹部层次的经典中性灰模"),
            ("PORCELAIN_MATTE", "景德镇素瓷白胚", "带凹部层次的温润哑光素瓷"),
            ("TERRACOTTA", "复古暖陶土", "带凹部层次的复古暖色陶土"),
            ("KEEP_ORIGINAL", "保留模型原材质", "不创建或替换模型材质"),
        ],
        default="CLAY_GRAY",
    )
    aspect: bpy.props.EnumProperty(
        name="画幅",
        items=[
            ("PORTRAIT_4_5", "小红书 / 作品集 4:5 (1080×1350)", "竖幅 1080×1350 像素"),
            ("SQUARE_1_1", "闲鱼首图 1:1 (1440×1440)", "方形 1440×1440 像素"),
            ("LANDSCAPE_16_9", "作品集横板 16:9 (1920×1080)", "横幅 1920×1080 像素"),
        ],
        default="PORTRAIT_4_5",
    )
    engine: bpy.props.EnumProperty(
        name="渲染引擎",
        items=[
            ("CYCLES", "Cycles 路径追踪", "优先使用 OptiX 或 CUDA 显卡"),
            ("EEVEE", "EEVEE 实时渲染", "快速生成实时渲染样片"),
        ],
        default="CYCLES",
    )
    samples: bpy.props.IntProperty(
        name="采样数",
        description="传给 Cycles 或 EEVEE 的渲染采样数",
        default=48,
        min=1,
        max=512,
    )
    auto_normalise: bpy.props.BoolProperty(
        name="自动居中落地并统一尺寸 (2.0m)",
        description="将目标雕塑包围盒居中、落在棚底并统一为 2.0 米高",
        default=True,
    )
    auto_smooth: bpy.props.BoolProperty(
        name="自动平滑着色",
        description="为所有目标雕塑面启用平滑着色",
        default=True,
    )
    file_prefix: bpy.props.StringProperty(
        name="文件名前缀（留空用模型名）",
        description="批量样片的文件名前缀；留空时使用第一个目标雕塑的名称",
        default="",
    )
    active_view: bpy.props.EnumProperty(
        name="当前机位",
        description="当前样片机位",
        items=[
            ("HERO45", "45°主图", "左前 38° 主图机位"),
            ("FRONT", "正面", "模型正面机位"),
            ("SIDE", "侧面", "模型正右侧机位"),
            ("BACK45", "背45°", "右后 3/4 背面机位"),
        ],
        default="HERO45",
        update=_update_active_view,
    )
    render_all: bpy.props.BoolProperty(
        name="单张按钮输出全部画幅",
        description="同时输出 4:5、1:1 和 16:9 三种画幅",
        default=False,
    )


class SSL51_OT_build_studio(bpy.types.Operator):
    bl_idname = "ssl51.build_studio"
    bl_label = "搭建影棚并定位相机"
    bl_description = "重建本脚本的影棚、准备目标雕塑，并立即设置机位与渲染参数"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            settings = context.scene.sculpt_studio_light_51
            existing_selection = _selected_subjects()
            _remove_owned_subjects()
            build_studio(context.scene)
            if str(settings.obj_path).strip():
                subjects = _import_obj(
                    settings.obj_path,
                    normalise=settings.auto_normalise,
                )
            elif existing_selection and not (len(existing_selection) == 1 and existing_selection[0].name == "Cube"):
                subjects = existing_selection
                if settings.auto_normalise:
                    subjects = _normalise_subject(subjects)
            else:
                subjects = _create_suzanne(
                    normalise=settings.auto_normalise,
                    auto_smooth=settings.auto_smooth,
                )
            _hide_startup_defaults(context.scene, keep_objects=subjects)
            if settings.auto_smooth:
                _set_smooth_shading(subjects)
            apply_material_preset(subjects, settings.preset)
            context.view_layer.objects.active = subjects[0]
            for obj in context.selected_objects:
                obj.select_set(False)
            for obj in subjects:
                obj.select_set(True)
            configure_camera(context.scene, settings.aspect, settings.active_view)
            _configure_render(context.scene, settings.engine, settings.samples)
            self.report(
                {"INFO"},
                "影棚与目标雕塑已就绪，相机已定位到%s。"
                % VIEWS[settings.active_view]["label"],
            )
            return {"FINISHED"}
        except Exception as exc:
            print("SSL51_BUILD_ERROR: %r" % (exc,), file=sys.stderr)
            self.report({"ERROR"}, "搭建失败：%s" % exc)
            return {"CANCELLED"}


class SSL51_OT_apply_preset(bpy.types.Operator):
    bl_idname = "ssl51.apply_preset"
    bl_label = "应用材质预设"
    bl_description = "为选中雕塑应用凹部层次材质；原材质模式不作任何替换"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            settings = context.scene.sculpt_studio_light_51
            subjects = _selected_subjects()
            if not subjects:
                raise ValueError("场景中未找到雕塑网格，请先导入模型或点击「搭建影棚」")
            apply_material_preset(subjects, settings.preset)
            if settings.preset == "KEEP_ORIGINAL":
                self.report({"INFO"}, "已保留模型原材质。")
            else:
                self.report({"INFO"}, "已应用材质预设：%s。" % PRESETS[settings.preset]["label"])
            return {"FINISHED"}
        except Exception as exc:
            print("SSL51_MATERIAL_ERROR: %r" % (exc,), file=sys.stderr)
            self.report({"ERROR"}, "材质应用失败：%s" % exc)
            return {"CANCELLED"}


class SSL51_OT_render(bpy.types.Operator):
    bl_idname = "ssl51.render"
    bl_label = "📷 渲染当前视角"
    bl_description = "按当前机位、画幅、材质和渲染引擎导出样片"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            settings = context.scene.sculpt_studio_light_51
            studio_camera = next(
                (obj for obj in bpy.data.objects if _owned(obj, "studio") and obj.type == "CAMERA"),
                None,
            )
            if studio_camera is None:
                build_studio(context.scene)
            subjects = _ensure_gui_subjects(context, settings)
            if not subjects:
                raise ValueError("场景中未找到雕塑网格，请先导入模型或点击「搭建影棚」")
            if settings.preset != "KEEP_ORIGINAL":
                apply_material_preset(subjects, settings.preset)
            aspects = list(ASPECTS.keys()) if settings.render_all else [settings.aspect]
            _render_paths(
                context.scene,
                subjects,
                settings.output_dir,
                settings.preset,
                settings.samples,
                aspects,
                settings.engine,
                view=settings.active_view,
            )
            configure_camera(context.scene, settings.aspect, settings.active_view)
            output_dir = _resolve_path(settings.output_dir, DEFAULT_OUTPUT_DIR)
            self.report({"INFO"}, "当前视角样片已导出到：%s" % output_dir)
            return {"FINISHED"}
        except Exception as exc:
            print("SSL51_RENDER_ERROR: %r" % (exc,), file=sys.stderr)
            self.report({"ERROR"}, "渲染失败：%s" % exc)
            return {"CANCELLED"}


class SSL51_OT_set_view(bpy.types.Operator):
    bl_idname = "ssl51.set_view"
    bl_label = "切换机位"
    bl_description = "立即将相机切换到指定展示机位"
    bl_options = {"REGISTER", "UNDO"}

    view: bpy.props.StringProperty(name="机位", default="HERO45")

    def execute(self, context):
        try:
            if self.view not in VIEWS:
                raise ValueError("未知机位：%s" % self.view)
            settings = context.scene.sculpt_studio_light_51
            configure_camera(context.scene, settings.aspect, self.view)
            settings.active_view = self.view
            self.report({"INFO"}, "已切换到%s机位。" % VIEWS[self.view]["label"])
            return {"FINISHED"}
        except Exception as exc:
            print("SSL51_VIEW_ERROR: %r" % (exc,), file=sys.stderr)
            self.report({"ERROR"}, "机位切换失败：%s" % exc)
            return {"CANCELLED"}


class SSL51_OT_render_four_views(bpy.types.Operator):
    bl_idname = "ssl51.render_four_views"
    bl_label = "📸 一键批量渲染 4 视角样片"
    bl_description = "按当前画幅、材质和引擎依次导出四个标准机位"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            settings = context.scene.sculpt_studio_light_51
            studio_camera = next(
                (
                    obj
                    for obj in bpy.data.objects
                    if _owned(obj, "studio") and obj.type == "CAMERA"
                ),
                None,
            )
            if studio_camera is None:
                build_studio(context.scene)
            subjects = _ensure_gui_subjects(context, settings)
            if not subjects:
                raise ValueError("场景中未找到雕塑网格，请先导入模型或点击「搭建影棚」")
            if settings.preset != "KEEP_ORIGINAL":
                apply_material_preset(subjects, settings.preset)
            try:
                _render_four_views(
                    context.scene,
                    subjects,
                    settings.output_dir,
                    settings.samples,
                    settings.aspect,
                    settings.engine,
                    file_prefix=settings.file_prefix,
                )
            finally:
                settings.active_view = "HERO45"
                configure_camera(context.scene, settings.aspect, "HERO45")
            output_dir = _resolve_path(settings.output_dir, DEFAULT_OUTPUT_DIR)
            self.report({"INFO"}, "4 个视角已导出到：%s" % output_dir)
            return {"FINISHED"}
        except Exception as exc:
            print("SSL51_BATCH_RENDER_ERROR: %r" % (exc,), file=sys.stderr)
            self.report({"ERROR"}, "批量渲染失败：%s" % exc)
            return {"CANCELLED"}


class SSL51_PT_panel(bpy.types.Panel):
    bl_idname = "SSL51_PT_panel"
    bl_label = "雕塑三点光灰模棚"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "雕塑样片棚"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.sculpt_studio_light_51
        layout.prop(settings, "obj_path")
        layout.prop(settings, "preset")
        layout.prop(settings, "aspect")
        layout.prop(settings, "engine")
        layout.prop(settings, "samples")
        layout.prop(settings, "auto_normalise")
        layout.prop(settings, "auto_smooth")
        layout.prop(settings, "file_prefix")
        layout.prop(settings, "render_all")
        layout.prop(settings, "output_dir")
        layout.separator()
        layout.label(text="展示机位")
        view_row = layout.row(align=True)
        for view, info in VIEWS.items():
            button = view_row.operator(
                "ssl51.set_view",
                text=info["label"],
                depress=settings.active_view == view,
            )
            button.view = view
        layout.prop(settings, "active_view")
        layout.separator()
        layout.operator("ssl51.build_studio", icon="LIGHT_SUN")
        layout.operator("ssl51.apply_preset", icon="MATERIAL")
        layout.operator("ssl51.render", icon="RENDER_STILL")
        layout.operator("ssl51.render_four_views", icon="RENDER_STILL")


_CLASSES = (
    SSL51_SceneSettings,
    SSL51_OT_build_studio,
    SSL51_OT_apply_preset,
    SSL51_OT_render,
    SSL51_OT_set_view,
    SSL51_OT_render_four_views,
    SSL51_PT_panel,
)
_REGISTERED = False


def register():
    """Register idempotently for repeated register()/unregister() calls."""
    global _REGISTERED
    if _REGISTERED and hasattr(bpy.types.Scene, "sculpt_studio_light_51"):
        return
    if hasattr(bpy.types.Scene, "sculpt_studio_light_51"):
        try:
            del bpy.types.Scene.sculpt_studio_light_51
        except AttributeError:
            pass
    for cls in _CLASSES:
        existing = getattr(bpy.types, cls.__name__, None)
        if existing is not None:
            try:
                bpy.utils.unregister_class(existing)
            except (RuntimeError, TypeError, ValueError):
                pass
        bpy.utils.register_class(cls)
    bpy.types.Scene.sculpt_studio_light_51 = bpy.props.PointerProperty(
        type=SSL51_SceneSettings
    )
    _REGISTERED = True


def unregister():
    """Unregister idempotently and in reverse dependency order."""
    global _REGISTERED
    if hasattr(bpy.types.Scene, "sculpt_studio_light_51"):
        try:
            del bpy.types.Scene.sculpt_studio_light_51
        except AttributeError:
            pass
    for cls in reversed(_CLASSES):
        existing = getattr(bpy.types, cls.__name__, None)
        if existing is None:
            continue
        try:
            bpy.utils.unregister_class(existing)
        except (RuntimeError, TypeError, ValueError):
            pass
    _REGISTERED = False


def _command_line(argv):
    parser = argparse.ArgumentParser(description="运行雕塑三点光灰模样片棚")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--obj-path", default="")
    parser.add_argument("--preset", choices=list(PRESETS), default="CLAY_GRAY")
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--aspect", choices=list(ASPECTS), default="PORTRAIT_4_5")
    parser.add_argument("--engine", choices=list(ENGINES), default="CYCLES")
    parser.add_argument("--view", choices=list(VIEWS), default="HERO45")
    parser.add_argument("--render-four-views", action="store_true")
    parser.add_argument("--file-prefix", default="")
    arguments = parser.parse_args(argv)
    return run_cli_smoke_test(
        arguments.output_dir,
        obj_path=arguments.obj_path,
        preset=arguments.preset,
        samples=arguments.samples,
        aspect=arguments.aspect,
        engine=arguments.engine,
        view=arguments.view,
        render_four_views=arguments.render_four_views,
        file_prefix=arguments.file_prefix,
    )


if __name__ == "__main__":
    register()
    if "--" in sys.argv:
        _command_line(sys.argv[sys.argv.index("--") + 1 :])
