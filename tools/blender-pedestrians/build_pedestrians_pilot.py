"""Build the ten street-view pedestrians using the existing QTSC rig and GLB conventions.

blender -b --factory-startup --python build_pedestrians_pilot.py -- <output-folder>
"""

import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_pedestrians as source
import build_pedestrians_hq as hq


SAMPLES_PER_FRAME = 3
FPS = source.FPS * SAMPLES_PER_FRAME

PILOT = {
    "office-casual": dict(sw=.117, bw=1.12, bd=1.18, arm=(3, 9), skin="#B98968",
                          shirt="#65725A", pants="#776D5D", shoe="#483E36", sole="#38342E",
                          side_part=True, short_sleeves=True, outfit="polo", stride=.27, frames=27),
    "office-woman": dict(sw=.114, bw=.94, bd=1.02, arm=(5, 13), skin="#D1AA8E",
                         shirt="#C9BCAC", pants="#4B505A", shoe="#483C34",
                         outfit="blouse", stride=.259, frames=27),
    "student-backpack": dict(sw=.112, bw=.99, bd=1.00, arm=(5, 12), skin="#BD8D6C",
                             shirt="#4D6D83", pants="#343C4A", shoe="#7D7F78", sole="#A49D8E",
                             outfit="zip", bag=("#4E5552", "#817258", .285, .150, .344),
                             stride=.30, frames=24),
    "student-hoodie": dict(bw=.99, bd=1.10, shirt="#8A554B", hood="#794A40", pants="#3C3C49",
                           shoe="#B3ACA2", outfit="hoodie", stride=.254, frames=26),
    "technician": dict(sw=.118, bw=1.08, shirt="#3A5066", pants="#424747", shoe="#383936",
                       outfit="utility", stride=.28, frames=27),
    "delivery-worker": dict(arm=(5, 11), arm_out=(.016, .025), shirt="#B76143", pants="#444748",
                            shoe="#413F3B", outfit="courier", short_sleeves=True,
                            bag=("#9B573B", "#464748", .307, .167, .351), stride=.27, frames=24),
    "security-staff": dict(sw=.115, shirt="#3D4B60", pants="#313B47", cap="#343D50", shoe="#282A29",
                           outfit="uniform", side_part=True, stride=.284, frames=27),
    "casual-visitor": dict(sw=.112, shirt="#77708B", pants="#92816E", shoe="#867E72", side_part=True,
                           short_sleeves=True, outfit="tee", stride=.265, frames=27),
    "elderly-woman": dict(sw=.111, bw=1.00, bd=1.13, shirt="#875C71", pants="#52474C", shoe="#554839",
                          outfit="blouse", lean=4, arm_swing=8, stride=.187, frames=32),
    "child": dict(hs=1.17, sw=.123, bw=.94, shirt="#C6A966", skin="#C99A77", pants="#426076",
                  shoe="#788582", sole="#ADA498", short_sleeves=True, outfit="tee",
                  bag=("#875350", "#704D45", .218, .116, .249), stride=.199, frames=22),
}


def emit(surface, color, weights):
    bmesh.ops.triangulate(surface, faces=[f for f in surface.faces if len(f.verts) > 4])
    hq.emit(surface, color, weights)


def head(spec, height):
    head_scale = spec.get("hs", 1.) * height
    center = Vector((0, .012 * height, .996 * height - .066 * head_scale))
    rx, ry, rz = (.049 * head_scale, .054 * head_scale, .066 * head_scale)
    azimuths, rings = 44, 26
    sagittal_uv = {}
    side_part = spec.get("side_part", False)
    style = spec.get("hairstyle", "short")

    def skull(x, y, z):
        jaw = hq.sstep(.05, -.96, z)
        width = 1 - (.07 if side_part else .20) * jaw
        front = max(0., y) ** 2.4

        def mound(at_x, at_z, wide, tall):
            return math.exp(-(((x - at_x) / wide) ** 2 + ((z - at_z) / tall) ** 2))

        relief = .17 * mound(0, -.12, .16, .36) + .22 * mound(0, -.29, .145, .13)
        relief += .11 * mound(0, -.50, .36, .20) + .16 * mound(0, -.79, .43, .19)
        relief += sum(.10 * mound(side * .55, -.22, .33, .22)
                      - .105 * mound(side * .40, .075, .26, .14) for side in (-1, 1))
        relief -= .08 * mound(0, .56, .92, .43)
        return center + Vector((rx * x * width, ry * (y + front * relief), rz * z))

    surface = bmesh.new()
    grid = []
    for j in range(1, rings):
        polar = math.pi * j / rings
        row = []
        for i in range(azimuths):
            azimuth = math.tau * (i / azimuths - .5)
            vertex = surface.verts.new(skull(math.sin(azimuth) * math.sin(polar),
                                              math.cos(azimuth) * math.sin(polar), math.cos(polar)))
            sagittal_uv[vertex] = (i / azimuths, 1 - j / rings)
            row.append(vertex)
        grid.append(row)
    top, bottom = [surface.verts.new(skull(0, 0, sign)) for sign in (1, -1)]
    sagittal_uv[top], sagittal_uv[bottom] = (None, 1.), (None, 0.)
    for i in range(azimuths):
        n = (i + 1) % azimuths
        surface.faces.new((top, grid[0][i], grid[0][n]))
        surface.faces.new((bottom, grid[-1][n], grid[-1][i]))
        for a, b in zip(grid, grid[1:]):
            surface.faces.new((a[n], a[i], b[i], b[n]))
    offset = len(hq.VERTS)
    coords = {offset + i: sagittal_uv[vertex] for i, vertex in enumerate(surface.verts)}
    emit(surface, spec["skin"], {"head": 1.})

    for side in (-1, 1):
        ear = center + Vector((side * rx * .93, -.014 * height, -.014 * height))
        emit(hq.ell_bm(ear, (.008 * height, .012 * height, .0175 * height), 8, 6,
                       rot=(0, math.radians(-side * 8), math.radians(side * 12))),
             spec["skin"], {"head": 1.})

    hair = bmesh.new()
    cap = []
    top = hair.verts.new(center + Vector((.005 * height, -.004 * height, rz + .010 * height)))
    hair_segments, hair_rings = 36, 8
    for j in range(1, hair_rings + 1):
        row = []
        for i in range(hair_segments):
            a = math.tau * (i / hair_segments - .5)
            ring_fraction = j / hair_rings
            front = hq.sstep(-.75, .90, math.cos(a))
            sweep = (.11 if side_part else .065) * math.sin(2 * a - .6)
            hairline_z = -.39 + .91 * front + sweep * front
            if style == "long":
                hairline_z -= .30 * (1 - front)
            if "cap" in spec:
                hairline_z = -.19 + .64 * front
            polar = math.acos(hairline_z) * ring_fraction
            x, y, z = math.sin(a) * math.sin(polar), math.cos(a) * math.sin(polar), math.cos(polar)
            crown = math.sin(polar) * (1. - hq.sstep(.56, 1, ring_fraction))
            lift = (.006 if side_part else .008) * height * crown
            lift *= 1 + .48 * math.cos((3 if side_part else 5) * a + polar * 1.7)
            # Keep a fabric rim on the cap and tuck an ordinary hairline into the scalp.
            rim = .0025 if "cap" in spec else -.002
            thickness = hq.lerp(.006, rim, hq.sstep(.76, 1, ring_fraction)) * height
            row.append(hair.verts.new(skull(x, y, z) + Vector((x, y, z)) * (lift + thickness)
                                      + Vector((.004 * height * (1 - ring_fraction), 0,
                                                .004 * height * (1 - ring_fraction)))))
        cap.append(row)
    base = hair.verts.new(center + Vector((0, -.02 * height, -.018 * height)))
    for i in range(hair_segments):
        n = (i + 1) % hair_segments
        hair.faces.new((top, cap[0][i], cap[0][n]))
        hair.faces.new((base, cap[-1][n], cap[-1][i]))
        for a, b in zip(cap, cap[1:]):
            hair.faces.new((a[n], a[i], b[i], b[n]))
    hair_color = spec.get("cap", spec["hair"])
    emit(hair, hair_color, {"head": 1.})
    if style == "long":
        long_hair = center + Vector((0, -.85 * ry, -.93 * rz))
        emit(hq.ell_bm(long_hair, (.89 * rx, .49 * ry, 1.39 * rz), 16, 12),
             hair_color, {"head": .65, "spine": .35})
    if style == "bun":
        bun = center + Vector((0, -1.05 * ry, .44 * rz))
        emit(hq.ell_bm(bun, (.48 * rx, .40 * ry, .33 * rz), 14, 10), hair_color, {"head": 1.})
    if "cap" in spec:
        brim = center + Vector((0, ry * 1.08, rz * .47))
        emit(hq.rbox_bm(brim, (1.86 * rx, .96 * ry, .008), .003, seg=2),
             hq.mix(hair_color, "#222732", .49), {"head": 1.})
    return coords


def hand(spec, side, bones, height):
    elbow, wrist = bones[f"forearm_{side}"][1:]
    direction = (wrist - elbow).normalized()
    inward = Vector((-1 if side == "L" else 1, 0, 0))
    across = inward.cross(direction).normalized()
    if across.y < 0:
        across.negate()
    rotation = Quaternion(direction, math.radians(22))
    inward = rotation @ inward
    across = rotation @ across
    size = height / 1.70
    sections = [(-.024, .022, -.019, .019), (.016, .029, -.017, .018),
                (.052, .040, -.014, .022), (.083, .039, -.012, .023),
                (.116, .030, -.004, .025), (.145, .022, .003, .024), (.159, .011, .009, .021)]
    mesh = hq.loft_bm(sections, 8, 2.0)
    for v in mesh.verts:
        x, y, z = v.co
        thumb = .007 * math.exp(-((y - .060) / .027) ** 2) * max(0, x / .04)
        v.co = wrist + size * (across * (x + thumb) + direction * y + inward * z)
    emit(mesh, spec["skin"], {f"forearm_{side}": 1.})


def shoe(spec, side, bones, height):
    ankle = bones[f"foot_{side}"][1]
    sections = [(-.040, .019, .005, .043), (-.035, .026, 0, .066), (-.01, .028, 0, .084),
                (.025, .029, 0, .065), (.073, .029, 0, .037), (.117, .024, 0, .029),
                (.131, .014, .008, .020)]
    mesh = hq.loft_bm(sections, 12, 3.0)
    for v in mesh.verts:
        v.co = height * v.co + Vector((ankle.x, ankle.y, ankle.z - .045 * height))
        if v.co.z < .004 * height:
            v.co.z = 0
    emit(mesh, lambda f: spec["sole"] if f.calc_center_median().z < .16 * .045 * height else spec["shoe"],
         {f"foot_{side}": 1.})


def backpack(body, height, bag):
    base, trim, width, depth, length = bag
    back = hq.surf_y(body, 0, .70 * height, -1)
    bag_center = back - .43 * depth
    pocket_center = bag_center - .5 * depth - .010
    emit(hq.rbox_bm((0, bag_center, .706 * height), (width, depth, length), .13 * width, seg=3),
         base, {"spine": 1.})
    emit(hq.rbox_bm((0, pocket_center, .675 * height), (.71 * width, .033, .34 * length), .010, seg=2),
         trim, {"spine": 1.})
    for side in (-1, 1):
        x = side * .35 * width
        sections = [(x, back - .048, .794), (x, -.049, .820), (x, .013, .827),
                    (x, hq.surf_y(body, x, .783 * height) + .011, .783),
                    (x * 1.05, hq.surf_y(body, x * 1.05, .713 * height) + .017, .713),
                    (x * 1.14, hq.surf_y(body, x * 1.14, .655 * height) + .014, .655),
                    (x * 1.25, .020, .626), (x * 1.08, back - .027, .632)]
        points = [Vector((px, y, z * height)) for px, y, z in sections]
        emit(hq.chain(points, .015, 6, (.43, 1)), trim, {"spine": 1.})


def geometry(spec):
    hq.VERTS.clear()
    hq.FACES.clear()
    hq.SEG.clear()
    hq.OFF = Vector((0, 0, 0))
    bones, point, *_ = hq.joints(spec)
    height = spec["H"]
    for name, (_, start, end) in bones.items():
        if name != "root":
            hq.SEG[name] = (start, end)
    hq.BODY_RATIO = .50
    body = hq.body_bm(spec, bones, point)
    for v in body.verts:
        x, y, z = v.co
        level = z / height
        side = 1 if x >= 0 else -1
        thigh = math.exp(-((level - .405) / .075) ** 2)
        waist_volume = math.exp(-((level - .613) / .145) ** 2)
        torso = 1 - hq.sstep(.17 * height, .46 * height, abs(x))
        # Keep the knee and ankle axes fixed while reshaping the clothed silhouette.
        v.co.x = x - .16 * (x - side * .056 * height) * thigh
        v.co.x += .22 * x * waist_volume * torso
        v.co.y = y * (1 - .11 * thigh + .12 * waist_volume * torso)
        if abs(x) > .114 * height and .48 < level < .65:
            _, elbow, wrist = bones["forearm_L" if x > 0 else "forearm_R"]
            across = min(1., max(0., (z - wrist.z) / (elbow.z - wrist.z)))
            center = wrist.lerp(elbow, across)
            trim_forearm = .15 * math.sin(math.pi * across)
            v.co.x += (center.x - v.co.x) * trim_forearm
            v.co.y += (center.y - v.co.y) * trim_forearm

    def cut(levels):
        for level in levels:
            bmesh.ops.bisect_plane(body, geom=[*body.verts, *body.edges, *body.faces], dist=.00004,
                                  plane_co=(0, 0, level), plane_no=(0, 0, 1))

    wrist_z = bones["forearm_L"][2].z
    polo = spec["outfit"] == "polo"
    waist = (.565 if polo else .55) * height
    sleeve = .699 * height if spec.get("short_sleeves") else wrist_z + .026
    cut([waist, waist + .010, sleeve, sleeve + .010])

    def neckline_offset(x, y):
        front = hq.sstep(.027, .059, y)
        opening = max(0., 1 - abs(x) / (.054 if polo else .067))
        depth = .050 if polo else .030
        return max(0., abs(x) - .026) * .47 - depth * front * opening

    for v in body.verts:
        v.co.z -= neckline_offset(v.co.x, v.co.y)
    neckline = .848 * height
    cut([neckline - .008, neckline])
    for v in body.verts:
        v.co.z += neckline_offset(v.co.x, v.co.y)
    bmesh.ops.remove_doubles(body, verts=body.verts[:], dist=.000012)
    loose = [v for v in body.verts if not v.link_faces]
    bmesh.ops.delete(body, geom=loose, context="VERTS")
    bmesh.ops.triangulate(body, faces=[f for f in body.faces if len(f.verts) > 4])
    body.normal_update()
    if "bag" in spec:
        backpack(body, height, spec["bag"])
    if "hood" in spec:
        hood = Vector((0, -.041 * height, .822 * height))
        emit(hq.ell_bm(hood, (.070 * height, .042 * height, .029 * height), 16, 9),
             spec["hood"], {"spine": 1.})

    shirt_edge = hq.mix(spec["shirt"], "#201D1A", .17)
    belt = hq.mix(spec["pants"], "#25211D", .34)
    centers = {face: face.calc_center_median() for face in body.faces}
    below_cuff = {face for face, co in centers.items() if co.z < sleeve + .010}
    cuff_and_forearms = set()
    for side in ("L", "R"):
        wrist = bones[f"forearm_{side}"][2]
        pending = [min(below_cuff, key=lambda f: (centers[f] - wrist).length_squared)]
        while pending:
            face = pending.pop()
            if face in cuff_and_forearms:
                continue
            cuff_and_forearms.add(face)
            pending.extend(connected for edge in face.edges for connected in edge.link_faces
                           if connected in below_cuff and connected not in cuff_and_forearms)

    def color(face):
        center = centers[face]
        x, y, z = center
        if face in cuff_and_forearms:
            return spec["skin"] if z < sleeve else shirt_edge
        neckline_z = z - neckline_offset(x, y)
        if neckline_z > neckline:
            return spec["skin"]
        if neckline_z > neckline - .008:
            return shirt_edge
        if z < waist:
            return spec["pants"]
        if z < waist + .010:
            return belt if spec["outfit"] in ("polo", "uniform", "blouse") else shirt_edge
        return spec["shirt"]

    shirts = {len(hq.FACES) + i for i, face in enumerate(body.faces)
              if color(face) == spec["shirt"] and centers[face].y > .045
              and abs(centers[face].x) < .160 * height}
    hq.emit(body, color, hq.skin_w)
    face_coords = head(spec, height)
    for side in "LR":
        hand(spec, side, bones, height)
        shoe(spec, side, bones, height)
    return bones, face_coords, shirts


def rgb(hex_color):
    return np.array([int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def paint_atlas(image, spec):
    """Paint eyelids, iris and mouth onto one continuous surface using spherical UVs."""
    width = hq.TEX
    pixels = np.empty(width * width * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    pixels = pixels.reshape(width, width, 4)
    u, v = np.meshgrid(np.linspace(0, 1, width), np.linspace(0, 1, width // 2))
    polar = math.pi * (1 - v)
    x, z = np.sin(math.tau * (u - .5)) * np.sin(polar), np.cos(polar)
    front = np.clip((np.cos(math.tau * (u - .5)) - .38) / .38, 0, 1)
    tint = rgb(spec["skin"])
    output = np.broadcast_to(tint, (*x.shape, 3)).copy()

    def paint(mask, color, strength=1.):
        opacity = np.clip(mask * front * strength, 0, 1)[..., None]
        output[:] += (color - output) * opacity

    def soft_shape(distance, softness=.16):
        return np.clip((1 - distance) / softness, 0, 1)

    cheek = np.exp(-(((np.abs(x) - .53) / .19) ** 2 + ((z + .25) / .27) ** 2))
    paint(cheek, tint * [.98, .80, .78], .31)
    paint(np.exp(-(((np.abs(x) - .40) / .24) ** 2 + ((z + .02) / .15) ** 2)), tint * [.69, .64, .66], .25)
    eye_x = (np.abs(x) - .402) / .166
    eye_z = z - (.063 + .022 * eye_x)
    lid = np.sqrt(np.clip(1 - eye_x ** 2, 0, 1))
    opening = soft_shape(np.abs(eye_z) / np.maximum(.042 * lid, .00001), .35) * (np.abs(eye_x) < 1)
    paint(opening, np.array([.70, .64, .58]), .96)
    iris = ((eye_x + .02) / .37) ** 2 + ((eye_z - .006) / .052) ** 2
    paint(opening * soft_shape(iris, .26), np.array([.22, .14, .10]))
    pupil = ((eye_x + .02) / .20) ** 2 + ((eye_z - .007) / .029) ** 2
    paint(opening * soft_shape(pupil), np.array([.095, .065, .058]))
    lash = np.exp(-((eye_z - .045 * lid) / .012) ** 2)
    paint(lash * soft_shape(np.abs(eye_x), .25), tint * [.28, .25, .26], .88)
    brow_x = (np.abs(x) - .408) / .203
    brow_z = .235 + .035 * (1 - brow_x ** 2) - .011 * brow_x
    brow = soft_shape(brow_x ** 2 + ((z - brow_z) / .025) ** 2, .45)
    paint(brow, tint * [.27, .24, .24], .87)
    nostril = soft_shape(((np.abs(x) - .103) / .027) ** 2 + ((z + .333) / .018) ** 2, .50)
    paint(nostril, tint * [.47, .37, .39], .61)
    lip_x = x / .274
    lip_z = z + .538 + .012 * lip_x ** 2
    paint(soft_shape(lip_x ** 2 + (lip_z / .050) ** 2, .51), tint * [.89, .63, .66], .69)
    paint(np.exp(-((lip_z - .009) / .010) ** 2) * soft_shape(np.abs(lip_x), .40), tint * [.53, .36, .38], .73)
    pixels[width // 2:, :, :3] = output

    x, z = np.meshgrid(np.linspace(-.24, .24, width), np.linspace(.52, .88, width // 4))
    pattern = np.ones(x.shape)
    crease = np.exp(-((np.abs(x) - .10 - (z - .66) * .19) / .012) ** 2 - ((z - .65) / .075) ** 2)
    pattern -= .065 * crease
    outfit = spec["outfit"]
    if outfit in ("polo", "blouse", "uniform"):
        band = np.exp(-(x / .010) ** 6 - ((z - .785) / .036) ** 6)
        pattern -= .10 * band
        for button in (.770, .793):
            pattern -= .23 * np.exp(-(x / .0028) ** 2 - ((z - button) / .0028) ** 2)
    if outfit in ("zip", "hoodie", "utility", "courier"):
        pattern -= .19 * np.exp(-(x / .0038) ** 2)
        pattern += .075 * np.exp(-((x - .0038) / .0018) ** 2)
    if outfit == "hoodie":
        pocket = np.exp(-(x / .072) ** 6 - ((z - .604) / .033) ** 8)
        pattern *= 1 - .10 * pocket
    shirt = pattern[..., None] * rgb(spec["shirt"])
    if outfit in ("utility", "courier"):
        stripe = np.exp(-((z - .656) / (.009 if outfit == "utility" else .005)) ** 8)
        shirt += (rgb("#A49E82") - shirt) * (stripe * .76)[..., None]
    if outfit == "uniform":
        badge = np.exp(-((x - .046) / .012) ** 6 - ((z - .751) / .010) ** 6)
        shirt += (rgb("#B3A479") - shirt) * (badge * .88)[..., None]
    pixels[width // 4:width // 2, :, :3] = shirt
    image.pixels.foreach_set(pixels.reshape(-1))
    image.update()


def atlas(mesh, coordinates, shirts, spec):
    uv = mesh.data.uv_layers.active.data
    image = next(n.image for n in mesh.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
    image.unpack(method="REMOVE")
    paint_atlas(image, spec)
    image.save()
    image.pack()
    next(n for n in mesh.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE").interpolation = "Linear"
    for polygon in mesh.data.polygons:
        loops = list(polygon.loop_indices)
        if polygon.vertices[0] in coordinates:
            pairs = [coordinates[index] for index in polygon.vertices]
            longitudes = [u for u, _ in pairs if u is not None]
            seam = max(longitudes) - min(longitudes) > .5
            pole = sum(u + (1 if seam and u < .5 else 0) for u in longitudes) / len(longitudes)
            for loop, (u, v) in zip(loops, pairs):
                u = pole if u is None else u + (1 if seam and u < .5 else 0)
                uv[loop].uv = (.001 + .998 * u, .503 + .495 * v)
            continue
        if polygon.index in shirts:
            for loop, index in zip(loops, polygon.vertices):
                x, _, z = mesh.data.vertices[index].co / spec["H"]
                uv[loop].uv = (.5 + x / .48, .251 + .248 * (z - .52) / .36)
            continue
        u, v = uv[loops[0]].uv
        # All these polygons sample one flat palette cell. Local UVs avoid collapsed triangles.
        axis = max(range(3), key=lambda i: abs(polygon.normal[i]))
        horizontal, vertical = [i for i in range(3) if i != axis]
        for loop, index in zip(loops, polygon.vertices):
            co = mesh.data.vertices[index].co
            uv[loop].uv = (u + .025 * co[horizontal], v + .025 * (co[vertical] - .70))
        coords = [uv[loop].uv for loop in loops]
        area = sum(a.x * b.y - a.y * b.x for a, b in zip(coords, coords[1:] + coords[:1]))
        if abs(area) < 1e-12:
            for i, loop in enumerate(loops):
                angle = math.tau * i / len(loops)
                uv[loop].uv = (u + .004 * math.cos(angle), v + .004 * math.sin(angle))


def gait(spec):
    height = spec["H"]
    thigh, calf = .23 * height, .225 * height
    stance = .58
    half_stride = spec["stride"]
    swing_tangent = -2 * half_stride * (1 - stance) / stance

    def foot(phase):
        if phase < stance:
            return half_stride * (1 - 2 * phase / stance), .045 * height, 0
        swing = (phase - stance) / (1 - stance)
        travel = half_stride * (2 * hq.sstep(0, 1, swing) - 1)
        travel += swing_tangent * swing * (1 - swing) * (1 - 2 * swing)
        return (travel,
                .045 * height + .084 * math.sin(math.pi * swing) ** 1.6,
                -8 * math.sin(math.tau * swing) * math.sin(math.pi * swing))

    def pose(phase):
        # Keep the clip boundary away from heel strike and toe-off.
        phase = (phase + .225) % 1
        feet = {"L": foot(phase), "R": foot((phase + .5) % 1)}
        extension = thigh + calf - .004
        hip = .498 * height
        for y, z, _ in feet.values():
            limit = z + math.sqrt(extension ** 2 - y ** 2)
            blend = max(.022 - abs(hip - limit), 0)
            hip = min(hip, limit) - blend ** 2 / .088
        sway = math.cos(math.tau * phase)
        lean = spec.get("lean", 0)
        result = {"hips_loc": (0, hip - .5 * height, 0),
                  "spine": (1.6 - lean, 3.0 * sway, 0), "head": (.5 * lean - .9, -1.55 * sway, 0)}
        for side, (y, z, pitch) in feet.items():
            down = hip - z
            reach_sq = y ** 2 + down ** 2
            knee = math.acos(max(-1., min(1., (reach_sq - thigh ** 2 - calf ** 2) / (2 * thigh * calf))))
            angle = math.atan2(y, down) + math.atan2(calf * math.sin(knee), thigh + calf * math.cos(knee))
            result[f"thigh_{side}"] = (math.degrees(angle), 0, 0)
            result[f"shin_{side}"] = (-math.degrees(knee), 0, 0)
            result[f"foot_{side}"] = (pitch - math.degrees(angle - knee), 0, 0)
            swing = -sway if side == "L" else sway
            result[f"arm_{side}"] = (spec.get("arm_swing", 13) * swing, 0, 0)
            result[f"forearm_{side}"] = (7 + 4 * swing, 0, 0)
        return result

    return pose


def idle(spec):
    base = source.idle_fn(spec, .6)

    def pose(phase):
        result = base(phase)
        result.pop("hips_loc")
        result.pop("hips")
        return result

    return pose


def export(name, output):
    source.clear()
    spec = {"sole": "#454542", **source.CHARS[name], **PILOT[name]}
    hq.OUT = str(output)
    bones, coordinates, shirts = geometry(spec)
    arm, mesh, _, palette = hq.finalize(name, spec, bones)
    atlas(mesh, coordinates, shirts, spec)
    bpy.context.view_layer.update()
    if "--qa-skill" in sys.argv:
        sys.path.insert(0, sys.argv[sys.argv.index("--qa-skill") + 1])
        import qa_check
        report = qa_check.run(objects=[mesh.name], profile="game", eps=.0007, tol=.002,
                              no_modifiers=True)
        (output / f"{name}-qa.json").write_text(json.dumps(report, indent=2))
        if not report["pass"]:
            raise RuntimeError(f"{name}: {report['errors']}")
    source.animate(arm, "Idle", 3 * FPS, idle(spec), bones)
    source.animate(arm, "Walk", spec["frames"] * SAMPLES_PER_FRAME, gait(spec), bones)
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    mesh.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.context.scene.render.fps = FPS
    filename = output / f"{name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(filename), export_format="GLB", use_selection=True,
                              export_yup=True, export_skins=True, export_animations=True,
                              export_animation_mode="NLA_TRACKS", export_force_sampling=True)
    Path(palette).unlink()
    return {"file": filename.name, "tris": sum(len(p.vertices) - 2 for p in mesh.data.polygons),
            "bytes": filename.stat().st_size, "height_m": round(mesh.dimensions.z, 3),
            "cycle_seconds": spec["frames"] / source.FPS,
            "nominal_speed_mps": round(2 * spec["stride"] / (.58 * spec["frames"] / source.FPS), 2)}


if __name__ == "__main__":
    output = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest = {"units": "m", "up": "+Y", "forward": "-Z", "origin": "ground between feet", "fps": FPS,
                "animations": ["Idle", "Walk"], "characters": [export(name, output) for name in PILOT]}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest))
