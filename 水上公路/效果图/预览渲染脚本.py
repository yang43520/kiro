import bpy, bmesh, math, random, sys, os
from mathutils import Vector

random.seed(7)
OUT = os.environ.get("OUT", "/projects/sandbox/render/out")
os.makedirs(OUT, exist_ok=True)
RES = float(os.environ.get("RES", "0.5"))
SAMPLES = int(os.environ.get("SAMPLES", "48"))
SHOTS = os.environ.get("SHOTS", "all")

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 8
sc.cycles.glossy_bounces = 4
sc.cycles.transmission_bounces = 6
sc.cycles.volume_bounces = 1
sc.cycles.sample_clamp_indirect = 10
sc.cycles.blur_glossy = 1.0
sc.cycles.caustics_reflective = False
sc.cycles.caustics_refractive = False
sc.cycles.volume_step_rate = 4.0
sc.cycles.volume_max_steps = 96
sc.render.resolution_x = 1920
sc.render.resolution_y = 1080
sc.render.resolution_percentage = int(RES * 100)
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
sc.render.film_transparent = False

def mat(name, color, rough=0.5, metal=0.0, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    for k, v in kw.items():
        b.inputs[k].default_value = v
    return m

def noise_mat(name, c1, c2, scale, rough=0.7, bump=0.3, emit=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = 8
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (*c1, 1); cr.color_ramp.elements[1].color = (*c2, 1)
    nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m

def add_obj(name, me, m=None):
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    if m: o.data.materials.append(m)
    return o

# ---------------- road profile ----------------
BR_X, BR_HALF = 420.0, 40.0   # bridge centre / half length
def zprof(x):
    d = abs(x - BR_X)
    base = 0.6
    if d < BR_HALF + 60:
        t = max(0.0, 1 - max(0.0, d - BR_HALF) / 60.0)
        return base + 2.5 * (0.5 - 0.5 * math.cos(math.pi * t))
    return base

X0, X1 = -4000.0, 6000.0
def strip(name, y0, y1, zoff, m, step=2.0, x0=X0, x1=X1, skip=None):
    bm = bmesh.new(); prev = None
    x = x0
    while x <= x1:
        z = zprof(x) + zoff
        a = bm.verts.new((x, y0, z)); b = bm.verts.new((x, y1, z))
        if prev and not (skip and skip(x)):
            bm.faces.new((prev[0], prev[1], b, a))
        prev = (a, b); x += step
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    return add_obj(name, me, m)

asphalt = noise_mat("asphalt", (0.045, 0.045, 0.048), (0.085, 0.082, 0.08), 180, 0.72, 0.15)
white = mat("paint_w", (0.62, 0.62, 0.6), 0.5)
yellow = mat("paint_y", (0.6, 0.42, 0.05), 0.5)
rock = noise_mat("rock", (0.03, 0.035, 0.03), (0.16, 0.16, 0.15), 1.6, 0.8, 1.2)
steel = mat("steel", (0.55, 0.56, 0.57), 0.38, 0.9)
concrete = noise_mat("concrete", (0.34, 0.33, 0.31), (0.5, 0.49, 0.46), 6, 0.85, 0.2)
lamp_head = mat("lamp_head", (0.2, 0.2, 0.2), 0.5, 0.0, **{"Emission Color": (1.0, 0.78, 0.55, 1), "Emission Strength": 6.0})

strip("road", -5.5, 5.5, 0.0, asphalt)
strip("shoulderN", 5.5, 7.0, 0.0, asphalt)
strip("shoulderS", -7.0, -5.5, 0.0, asphalt)
for y, mm in ((0.12, yellow), (-0.12, yellow)):
    strip("cl", y - 0.06, y + 0.06, 0.004, mm, step=4)
for y in (5.35, -5.35):
    strip("edge", y - 0.075, y + 0.075, 0.004, white, step=4)

# causeway (trapezoid) with gap under bridge
def causeway():
    bm = bmesh.new()
    rows = [(-12.0, -0.6), (-7.0, 0.0), (7.0, 0.0), (12.0, -0.6)]
    prev = None; x = X0
    while x <= X1:
        inside = abs(x - BR_X) < BR_HALF - 2
        if inside:
            prev = None; x += 4; continue
        z = min(zprof(x), 0.6)
        vs = [bm.verts.new((x, y, (z - 0.01) + dz)) for y, dz in rows]
        if prev:
            for i in range(3):
                bm.faces.new((prev[i], prev[i + 1], vs[i + 1], vs[i]))
        prev = vs; x += 4
    me = bpy.data.meshes.new("causeway"); bm.to_mesh(me); bm.free()
    o = add_obj("causeway", me, rock)
    sub = o.modifiers.new("sub", "SUBSURF"); sub.levels = 1; sub.render_levels = 2
    return o
causeway()
# ramp fill near bridge (under raised road)

# scatter rocks along causeway
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.6)
proto = bpy.context.object; proto.name = "rockproto"; proto.data.materials.append(rock)
d = proto.modifiers.new("d", "DISPLACE"); tex = bpy.data.textures.new("rt", "VORONOI"); tex.noise_scale = 0.6; d.texture = tex; d.strength = 0.35
proto.location = (0, 0, -100)
for i in range(1400):
    x = random.uniform(-900, 2600)
    if abs(x - BR_X) < BR_HALF + 10: continue
    side = random.choice((-1, 1))
    y = side * random.uniform(7.5, 12.5)
    o = proto.copy(); o.data = proto.data; sc.collection.objects.link(o)
    s = random.uniform(0.6, 1.5)
    o.scale = (s * random.uniform(0.8, 1.4), s, s * random.uniform(0.5, 0.9))
    o.rotation_euler = (random.random() * 6, random.random() * 6, random.random() * 6)
    o.location = (x, y, -0.55 + (12.5 - abs(y)) / 5.5 * 0.5 + random.uniform(-0.15, 0.1))

# bridge deck, walls, piers
bm = bmesh.new()
prev = None; x = BR_X - BR_HALF - 60
while x <= BR_X + BR_HALF + 60:
    z = zprof(x) - 0.05
    vs = [bm.verts.new((x, y, z + dz)) for y, dz in ((-7.6, 1.0), (-7.6, -1.0), (7.6, -1.0), (7.6, 1.0))]
    if prev:
        for i in range(3):
            bm.faces.new((prev[i], prev[i + 1], vs[i + 1], vs[i]))
    prev = vs; x += 1
me = bpy.data.meshes.new("deck"); bm.to_mesh(me); bm.free(); add_obj("deck", me, concrete)
for px in (BR_X - 13.3, BR_X + 13.3):
    for py in (-4.5, 4.5):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.75, depth=6, location=(px, py, -1.0))
        bpy.context.object.data.materials.append(concrete)

# guardrail + posts
rail_skip = lambda x: abs(x - BR_X) < BR_HALF
for y in (7.0, -7.0):
    bm = bmesh.new(); prev = None; x = X0
    while x <= X1:
        if rail_skip(x): prev = None; x += 2; continue
        z = zprof(x)
        a = bm.verts.new((x, y, z + 0.45)); b = bm.verts.new((x, y, z + 0.75))
        if prev: bm.faces.new((prev[0], prev[1], b, a))
        prev = (a, b); x += 2
    me = bpy.data.meshes.new("rail"); bm.to_mesh(me); bm.free()
    o = add_obj("rail", me, steel); s = o.modifiers.new("s", "SOLIDIFY"); s.thickness = 0.06
    # posts via array
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-1200, y + (0.1 if y > 0 else -0.1), 0.6 + 0.4))
    p = bpy.context.object; p.scale = (0.12, 0.12, 0.8); bpy.ops.object.transform_apply(scale=True)
    p.data.materials.append(steel)
    ar = p.modifiers.new("a", "ARRAY"); ar.count = 900; ar.use_relative_offset = False; ar.use_constant_offset = True; ar.constant_offset_displace = (4, 0, 0)

# lamps every 50 m north side
def lamp(x):
    z = zprof(x); y = 7.8
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.12, radius2=0.06, depth=10, location=(x, y, z + 5))
    bpy.context.object.data.materials.append(steel)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y - 1.0, z + 10))
    a = bpy.context.object; a.scale = (0.08, 2.0, 0.08); a.data.materials.append(steel)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y - 2.0, z + 9.95))
    h = bpy.context.object; h.scale = (0.35, 0.7, 0.1); h.data.materials.append(lamp_head)
for x in range(-1200, 4000, 50):
    if abs(x - BR_X) < BR_HALF: continue
    lamp(float(x))

# water + seabed
water = mat("water", (0.8, 0.9, 0.9), 0.02, 0.0, **{"Transmission Weight": 1.0, "IOR": 1.33})
bpy.ops.mesh.primitive_plane_add(size=60000, location=(0, 0, 0))
wp = bpy.context.object; wp.name = "water"; wp.data.materials.append(water)
sand = noise_mat("sand", (0.5, 0.47, 0.4), (0.68, 0.64, 0.56), 0.4, 0.6, 0.4)
bpy.ops.mesh.primitive_plane_add(size=60000, location=(0, 0, -0.35))
sp = bpy.context.object; sp.data.materials.append(sand)
deep = mat("deep", (0.03, 0.06, 0.07), 0.6)
bpy.ops.mesh.primitive_cube_add(size=1, location=(BR_X, 0, -1.4))
ch = bpy.context.object; ch.scale = (28, 3000, 2); ch.data.materials.append(deep)

# sandbars
bar = noise_mat("bar", (0.32, 0.24, 0.14), (0.42, 0.33, 0.2), 3, 0.65, 0.5)
suaeda = noise_mat("suaeda", (0.12, 0.03, 0.03), (0.2, 0.05, 0.04), 8, 0.8, 0.6)
for (bx, by, sx, sy) in [(-300, -260, 60, 18), (1500, -300, 50, 15), (-700, 420, 70, 20), (2600, 620, 60, 16), (900, -420, 28, 9)]:
    for k in range(5):
        ox, oy = random.uniform(-sx, sx) * 0.7, random.uniform(-sy, sy) * 0.6
        f = random.uniform(0.4, 0.8)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=12, radius=1, location=(bx + ox, by + oy, -0.2))
        b = bpy.context.object; b.scale = (sx * f, sy * f * random.uniform(0.6, 1.2), 0.32); b.rotation_euler.z = random.uniform(-0.5, 0.5); b.data.materials.append(bar if k else suaeda)

# old posts rows
wood = noise_mat("wood", (0.12, 0.09, 0.06), (0.25, 0.2, 0.14), 20, 0.75)
for row in range(5):
    ox, oy = random.uniform(-600, 2500), random.choice((-1, 1)) * random.uniform(60, 400)
    ang = random.uniform(0, math.pi)
    for k in range(random.randint(30, 70)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.08, depth=1.2, location=(ox + k * 2.5 * math.cos(ang) + random.uniform(-0.3, 0.3), oy + k * 2.5 * math.sin(ang) + random.uniform(-0.3, 0.3), 0.1))
        bpy.context.object.data.materials.append(wood)

# oyster farm (south-east of bridge)
bamboo = noise_mat("bamboo", (0.42, 0.37, 0.25), (0.55, 0.5, 0.36), 30, 0.6)
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.05, depth=2.2, location=(BR_X + 20, -40, 0.5))
pole = bpy.context.object; pole.data.materials.append(bamboo)
a1 = pole.modifiers.new("ax", "ARRAY"); a1.count = 130; a1.use_relative_offset = False; a1.use_constant_offset = True; a1.constant_offset_displace = (1.5, 0, 0)
a2 = pole.modifiers.new("ay", "ARRAY"); a2.count = 70; a2.use_relative_offset = False; a2.use_constant_offset = True; a2.constant_offset_displace = (0, -1.6, 0)
rope = mat("rope", (0.05, 0.2, 0.45), 0.6)
for j in range(70):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(BR_X + 20 + 97, -40 - j * 1.6, 1.4))
    r = bpy.context.object; r.scale = (194, 0.03, 0.03); r.data.materials.append(rope)
# boat
boatw = mat("boat_w", (0.6, 0.6, 0.58), 0.6); boatb = mat("boat_b", (0.05, 0.15, 0.35), 0.55)
bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(BR_X - 6, 14, 0.1))
bt = bpy.context.object; bt.scale = (3, 0.9, 0.45); bt.data.materials.append(boatb)
bpy.ops.mesh.primitive_cube_add(size=1, location=(BR_X - 6, 14, 0.42))
bt2 = bpy.context.object; bt2.scale = (4.6, 1.3, 0.12); bt2.data.materials.append(boatw)

# cars
def car(name, x, y, color, L=4.8, W=1.85, H=1.5, roofbox=False):
    paint = mat(name + "_p", color, 0.15, 0.5, **{"Coat Weight": 1.0, "Coat Roughness": 0.03})
    glass = mat(name + "_g", (0.01, 0.01, 0.012), 0.05, 0.0)
    z = zprof(x)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + 0.35 + H * 0.28))
    b = bpy.context.object; b.scale = (L, W, H * 0.55); b.data.materials.append(paint)
    bv = b.modifiers.new("bv", "BEVEL"); bv.width = 0.18; bv.segments = 4
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x - L * 0.06, y, z + 0.35 + H * 0.72))
    c = bpy.context.object; c.scale = (L * 0.62, W * 0.88, H * 0.38); c.data.materials.append(glass)
    bv = c.modifiers.new("bv", "BEVEL"); bv.width = 0.12; bv.segments = 3
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x - L * 0.06, y, z + 0.35 + H * 0.91))
    r = bpy.context.object; r.scale = (L * 0.55, W * 0.82, 0.04); r.data.materials.append(paint)
    tl = mat(name + "_tl", (0.3, 0, 0), 0.4, 0.0, **{"Emission Color": (1, 0.02, 0.01, 1), "Emission Strength": 8})
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x - L / 2 - 0.01, y, z + 0.35 + H * 0.42))
    t = bpy.context.object; t.scale = (0.04, W * 0.9, 0.08); t.data.materials.append(tl)
    if roofbox:
        bx = mat(name + "_bx", (0.2, 0.21, 0.22), 0.45)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x - 0.3, y, z + 0.35 + H * 0.97 + 0.18))
        k = bpy.context.object; k.scale = (1.6, 0.8, 0.3); k.data.materials.append(bx)
        bv = k.modifiers.new("bv", "BEVEL"); bv.width = 0.12; bv.segments = 3
    for wx in (x - L * 0.32, x + L * 0.32):
        for wy in (y - W * 0.46, y + W * 0.46):
            bpy.ops.mesh.primitive_cylinder_add(radius=0.34, depth=0.24, location=(wx, wy, z + 0.34), rotation=(math.pi / 2, 0, 0))
            bpy.context.object.data.materials.append(glass)

CAR_X = float(os.environ.get("CAR_X", "200"))
car("hero", CAR_X, -2.0, (0.32, 0.025, 0.02), roofbox=True)
car("van", CAR_X + 140, 2.0, (0.75, 0.75, 0.74), 5.6, 2.0, 2.3)
car("blue", CAR_X - 90, 2.0, (0.03, 0.12, 0.4))
car("silver", CAR_X + 260, -2.0, (0.45, 0.46, 0.48), 4.7, 1.9, 1.75)
car("yellow", CAR_X + 520, 2.0, (0.6, 0.45, 0.05), 5.2, 1.9, 2.0)
car("truck", CAR_X + 900, -2.0, (0.5, 0.15, 0.08), 16, 2.5, 3.8)
car("far1", CAR_X + 1500, 2.0, (0.6, 0.6, 0.6))
car("far2", CAR_X - 600, -2.0, (0.1, 0.1, 0.1))

# distant island
isl = mat("island", (0.08, 0.07, 0.09), 0.8)
for (ix, iy, s) in [(9000, -12000, 1600), (10500, -12500, 1200), (7800, -11500, 900), (12000, -13500, 1400)]:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1, location=(ix, iy, -s * 0.55))
    o = bpy.context.object; o.scale = (s * 1.6, s * 1.1, s * 0.9); o.data.materials.append(isl)
# wind turbines north
tw = mat("turbine", (0.75, 0.75, 0.75), 0.4)
for k in range(12):
    tx, ty = 6000 + k * 700, 16000 + random.uniform(-500, 500)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=2.5, depth=110, location=(tx, ty, 55)); bpy.context.object.data.materials.append(tw)
    for bl in range(3):
        a = bl * 2 * math.pi / 3 + k
        bpy.ops.mesh.primitive_cube_add(size=1, location=(tx + 0, ty - 3, 110 + 28 * math.cos(a)))
        o = bpy.context.object; o.scale = (1.5, 0.6, 56); o.rotation_euler = (a, 0, 0)
        o.location = (tx, ty - 3, 110 + 28 * math.cos(a)); o.location.y = ty - 3
        o.data.materials.append(tw)

# clouds (volumes)
def cloud(loc, size, dens=0.08):
    dens *= float(os.environ.get("CLD","2.0"))
    m = bpy.data.materials.new("cloud"); m.use_nodes = True; nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    out = nt.nodes["Material Output"]
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (1, 1, 1, 1); pv.inputs["Anisotropy"].default_value = 0.7
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 10; nz.inputs["Roughness"].default_value = 0.65; nz.inputs["Distortion"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    # spherical falloff
    vm = nt.nodes.new("ShaderNodeVectorMath"); vm.operation = 'LENGTH'
    nt.links.new(tc.outputs["Object"], vm.inputs[0])
    sub = nt.nodes.new("ShaderNodeMath"); sub.operation = 'SUBTRACT'; sub.inputs[0].default_value = 1.0
    nt.links.new(vm.outputs["Value"], sub.inputs[1])
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = 'MULTIPLY'
    nt.links.new(sub.outputs[0], mul.inputs[0]); nt.links.new(nz.outputs["Fac"], mul.inputs[1])
    cr = nt.nodes.new("ShaderNodeMapRange"); cr.inputs["From Min"].default_value = 0.18; cr.inputs["From Max"].default_value = 0.5
    cr.inputs["To Max"].default_value = dens
    nt.links.new(mul.outputs[0], cr.inputs["Value"])
    nt.links.new(cr.outputs["Result"], pv.inputs["Density"])
    nt.links.new(pv.outputs[0], out.inputs["Volume"])
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1, location=loc)
    o = bpy.context.object; o.scale = size; o.data.materials.append(m)
    return o
for k in range(14):
    cx = random.uniform(14000, 32000); cy = random.uniform(-16000, 16000)
    cloud((cx, cy, random.uniform(1800, 3200)), (random.uniform(3000, 6000), random.uniform(2500, 4500), random.uniform(500, 900)), 0.006)
# cirrus sheet (emission + transparency) overhead so top-down water reflects it
cm = bpy.data.materials.new("cirrus"); cm.use_nodes = True; cn = cm.node_tree
cn.nodes.remove(cn.nodes["Principled BSDF"]); co = cn.nodes["Material Output"]
ctc = cn.nodes.new("ShaderNodeTexCoord"); cmap = cn.nodes.new("ShaderNodeMapping"); cmap.inputs["Scale"].default_value = (1.6, 1.0, 1.0)
cn.links.new(ctc.outputs["Object"], cmap.inputs["Vector"])
cnz = cn.nodes.new("ShaderNodeTexNoise"); cnz.inputs["Scale"].default_value = 3.0; cnz.inputs["Detail"].default_value = 10; cnz.inputs["Roughness"].default_value = 0.62
cn.links.new(cmap.outputs["Vector"], cnz.inputs["Vector"])
ccr = cn.nodes.new("ShaderNodeMapRange"); ccr.inputs["From Min"].default_value = 0.55; ccr.inputs["From Max"].default_value = 0.78
cn.links.new(cnz.outputs["Fac"], ccr.inputs["Value"])
cem = cn.nodes.new("ShaderNodeEmission"); cem.inputs["Color"].default_value = (1.0, 0.5, 0.4, 1); cem.inputs["Strength"].default_value = float(os.environ.get("CIRRUS","1.4"))
ctr = cn.nodes.new("ShaderNodeBsdfTransparent")
cmx = cn.nodes.new("ShaderNodeMixShader")
cn.links.new(ccr.outputs["Result"], cmx.inputs["Fac"]); cn.links.new(ctr.outputs[0], cmx.inputs[1]); cn.links.new(cem.outputs[0], cmx.inputs[2])
cn.links.new(cmx.outputs[0], co.inputs["Surface"])
bpy.ops.mesh.primitive_plane_add(size=1, location=(4000, 0, 8000))
cp = bpy.context.object; cp.scale = (60000, 60000, 1); cp.data.materials.append(cm)
cp.visible_shadow = False

# world: Nishita
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
nt = w.node_tree; bg = nt.nodes["Background"]
sky = nt.nodes.new("ShaderNodeTexSky"); sky.sky_type = 'NISHITA'
sky.sun_elevation = math.radians(float(os.environ.get("SUN_EL", "3.5")))
sky.sun_rotation = math.radians(float(os.environ.get("SUN_ROT", "104")))
sky.dust_density = float(os.environ.get("DUST","0.6")); sky.air_density = 1.0; sky.sun_size = math.radians(0.6); sky.sun_intensity = 0.6
nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = float(os.environ.get("SKY_STR", "0.35"))
# sun lamp aligned
sun_dir_el = sky.sun_elevation; sun_rot = sky.sun_rotation
bpy.ops.object.light_add(type='SUN')
sun = bpy.context.object; sun.data.energy = float(os.environ.get("SUN_E", "2.2")); sun.data.angle = math.radians(0.6)
sun.data.color = (1.0, 0.62, 0.36)
# Nishita rotation: 0 => sun at +Y? orient sun to point from that direction
dx = math.sin(sun_rot) * math.cos(sun_dir_el); dy = math.cos(sun_rot) * math.cos(sun_dir_el); dz = math.sin(sun_dir_el)
sun_vec = Vector((dx, dy, dz))
sun.rotation_euler = (-sun_vec).to_track_quat('-Z', 'Y').to_euler()

# clay override material for whitebox
clay = mat("clay", (0.55, 0.55, 0.55), 0.7)

cam_data = bpy.data.cameras.new("cam"); cam_data.lens = 24; cam_data.clip_end = 80000; cam_data.clip_start = 0.5
cam = bpy.data.objects.new("cam", cam_data); sc.collection.objects.link(cam); sc.camera = cam

def shoot(name, loc, pitch_down_deg, expo=0.0):
    sc.view_settings.exposure = expo
    # pitch_down 90 => straight down with image-top = east (+X)
    cam.location = loc
    p = math.radians(90 - pitch_down_deg)
    cam.rotation_euler = (p, 0, math.radians(-90) if pitch_down_deg < 89 else 0.0)
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("WROTE", sc.render.filepath, flush=True)

shots = {
    "03_topdown_car": (lambda: shoot("03_topdown_car", (CAR_X + 25, 0.0, 100.0), 90, 1.6)),
    "04_bridge_farm": (lambda: shoot("04_bridge_farm", (BR_X + 30, -20.0, 100.0), 90, 1.6)),
    "05_tilt30": (lambda: shoot("05_tilt30", (CAR_X - 70, 0.0, 40.0), 28, 0.8)),
    "06_final_horizon": (lambda: shoot("06_final_horizon", (CAR_X - 380, 0.0, 120.0), 7, 0.3)),
}
def whitebox(name, loc, pitch):
    vl = bpy.context.view_layer
    vl.material_override = clay
    old = bg.inputs["Strength"].default_value
    nt.links.remove(bg.inputs["Color"].links[0]); bg.inputs["Color"].default_value = (0.8, 0.8, 0.8, 1); bg.inputs["Strength"].default_value = 3.0
    sun.hide_render = True
    shoot(name, loc, pitch, 0.6)
    vl.material_override = None; sun.hide_render = False
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"]); bg.inputs["Strength"].default_value = old
shots["01_whitebox"] = lambda: whitebox("01_whitebox", (BR_X - 40, -10.0, 170.0), 90)
shots["02a_clay"] = lambda: whitebox("02a_clay", (CAR_X + 40, 0.0, 160.0), 90)
shots["02b_final"] = lambda: shoot("02b_final", (CAR_X + 40, 0.0, 160.0), 90, 1.6)

want = list(shots) if SHOTS == "all" else SHOTS.split(",")
for k in want:
    shots[k]()
