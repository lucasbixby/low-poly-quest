@tool
extends Node3D
class_name HorizonLandscape

## Flat, low-poly landscape silhouettes all the way round the horizon:
## a far mountain range, a band of rolling hills in front of it, and a
## treeline (pines and round treetops) closest in.
##
## Each layer is a 2D outline wrapped into a ring around the camera,
## like a theatre backdrop. Faces are flat colours with a lit side and a
## shadow side on every slope, and they fade into the haze colour toward
## the bottom, so farther layers read as farther away.
##
## The rings follow the active camera's position (not its rotation), so
## like the sky they always sit on the horizon and never get closer as
## the street rolls. Put this node anywhere in the scene; it's a @tool
## script, so the landscape also shows in the editor. The meshes are
## rebuilt on load and aren't saved into the scene.
##
## For a day/night cycle, set `tint` (multiplies every colour) and
## `haze_color` from the sky script; both update live without a rebuild.

## Multiplies every colour in the landscape. White = as designed. Drive
## this from a day/night cycle (e.g. dark blue at night, warm at dusk).
@export var tint: Color = Color(1, 1, 1):
	set(v):
		tint = v
		_update_material()
## Colour the bottoms of the shapes fade into. Matching it to the sky's
## horizon colour makes the landscape melt into the distance.
@export var haze_color: Color = Color(0.66, 0.67, 0.69):
	set(v):
		haze_color = v
		_update_material()
## Follow the active camera so the landscape stays on the horizon.
## Off = stays where this node is (handy for looking at it in the editor).
@export var follow_camera: bool = true
## Change for a different (but repeatable) landscape.
@export var random_seed: int = 3:
	set(v):
		random_seed = v
		_queue_rebuild()

@export_group("Mountains")
@export var mountains_enabled: bool = true:
	set(v):
		mountains_enabled = v
		_queue_rebuild()
## Distance from the camera, in metres.
@export var mountains_radius: float = 1400.0:
	set(v):
		mountains_radius = v
		_queue_rebuild()
## Tallest peaks, in degrees above the horizon (as seen from the camera).
@export_range(0.5, 30.0) var mountains_height_degrees: float = 17.0:
	set(v):
		mountains_height_degrees = v
		_queue_rebuild()
@export var mountains_color: Color = Color(0.44, 0.49, 0.68):
	set(v):
		mountains_color = v
		_queue_rebuild()
## Light-coloured caps on the tallest peaks.
@export var mountains_snow: bool = true:
	set(v):
		mountains_snow = v
		_queue_rebuild()

@export_group("Hills")
@export var hills_enabled: bool = true:
	set(v):
		hills_enabled = v
		_queue_rebuild()
@export var hills_radius: float = 1100.0:
	set(v):
		hills_radius = v
		_queue_rebuild()
@export_range(0.5, 30.0) var hills_height_degrees: float = 3.5:
	set(v):
		hills_height_degrees = v
		_queue_rebuild()
@export var hills_color: Color = Color(0.42, 0.60, 0.42):
	set(v):
		hills_color = v
		_queue_rebuild()

@export_group("Treeline")
@export var trees_enabled: bool = true:
	set(v):
		trees_enabled = v
		_queue_rebuild()
@export var trees_radius: float = 850.0:
	set(v):
		trees_radius = v
		_queue_rebuild()
@export_range(0.2, 10.0) var trees_height_degrees: float = 1.8:
	set(v):
		trees_height_degrees = v
		_queue_rebuild()
@export var trees_color: Color = Color(0.20, 0.36, 0.28):
	set(v):
		trees_color = v
		_queue_rebuild()

## Haze fades in over this many degrees under the horizon.
const HAZE_BAND_DEGREES := 4.0
## Lit and shadow side brightness of each slope.
const LIT := 1.08
const SHADE := 0.80
## How much of the haze colour the bottom of each layer gets (farther
## layers are hazier).
const MOUNTAINS_HAZE := 0.6
const HILLS_HAZE := 0.45
const TREES_HAZE := 0.3
## How far below the horizon each layer reaches, in degrees. The treeline
## goes a long way down so it also covers the empty space below the
## horizon past the ends of the street.
const MOUNTAINS_DEPTH := 6.0
const HILLS_DEPTH := 8.0
const TREES_DEPTH := 60.0

var _material: ShaderMaterial
var _layers: Array[MeshInstance3D] = []
var _rebuild_queued := false


func _ready() -> void:
	_rebuild()


func _queue_rebuild() -> void:
	if not is_inside_tree() or _rebuild_queued:
		return
	_rebuild_queued = true
	_rebuild.call_deferred()


func _process(_delta: float) -> void:
	if not follow_camera:
		for l in _layers:
			l.top_level = false
			l.position = Vector3.ZERO
		return
	var cam := _active_camera()
	if cam == null:
		return
	var p := cam.global_position
	for l in _layers:
		l.top_level = true
		l.global_transform = Transform3D(Basis.IDENTITY, p)


func _active_camera() -> Camera3D:
	if Engine.is_editor_hint():
		var ei = Engine.get_singleton(&"EditorInterface")
		if ei:
			var vp = ei.get_editor_viewport_3d(0)
			if vp:
				return vp.get_camera_3d()
		return null
	return get_viewport().get_camera_3d()


func _rebuild() -> void:
	_rebuild_queued = false
	for l in _layers:
		l.queue_free()
	_layers.clear()

	if _material == null:
		_material = ShaderMaterial.new()
		_material.shader = preload("res://assets/world/horizon/horizon_landscape.gdshader")
	_update_material()

	var rng := RandomNumberGenerator.new()
	# Back to front so the nearest layer is drawn last (depth sorts it
	# anyway; the order just keeps the node list readable).
	if mountains_enabled:
		rng.seed = random_seed * 1013 + 1
		_add_layer("Mountains", _mountain_profile(rng), mountains_radius,
				mountains_height_degrees, mountains_color, MOUNTAINS_DEPTH, MOUNTAINS_HAZE,
				mountains_snow)
	if hills_enabled:
		rng.seed = random_seed * 1013 + 2
		_add_layer("Hills", _hill_profile(rng), hills_radius,
				hills_height_degrees, hills_color, HILLS_DEPTH, HILLS_HAZE, false)
	if trees_enabled:
		rng.seed = random_seed * 1013 + 3
		_add_layer("Treeline", _tree_profile(rng), trees_radius,
				trees_height_degrees, trees_color, TREES_DEPTH, TREES_HAZE, false)
	_process(0.0)


func _update_material() -> void:
	if _material:
		_material.set_shader_parameter("tint", tint)
		_material.set_shader_parameter("haze_color", haze_color)


# --- Outlines -----------------------------------------------------------
# A profile is a closed list of Vector2(angle in degrees 0..360, height
# 0..1). The first and last points are at 0 and 360 with the same height
# so the ring joins up without a seam.

## Jagged peaks and valleys, grouped into ranges with low gaps between.
func _mountain_profile(rng: RandomNumberGenerator) -> PackedVector2Array:
	var noise := _ring_noise(rng.randi(), 2.5)
	var pts := PackedVector2Array()
	var a := 0.0
	var peak := true
	while a < 360.0:
		var range_h := clampf(0.65 + noise.call(a) * 0.7, 0.4, 1.0)
		var h: float
		if peak:
			h = range_h * rng.randf_range(0.7, 1.0)
		else:
			h = range_h * rng.randf_range(0.3, 0.65)
		pts.append(Vector2(a, h))
		a += rng.randf_range(2.0, 5.5) if peak else rng.randf_range(1.5, 4.5)
		peak = not peak
	return _close(pts)


## Gentle rolling hills: few points, smooth noise.
func _hill_profile(rng: RandomNumberGenerator) -> PackedVector2Array:
	var noise := _ring_noise(rng.randi(), 5.0)
	var pts := PackedVector2Array()
	var a := 0.0
	while a < 360.0:
		var h := clampf(0.55 + noise.call(a) * 0.8, 0.3, 1.0)
		pts.append(Vector2(a, h))
		a += rng.randf_range(3.0, 7.0)
	return _close(pts)


## A low wooded band with pointy pines and lumpy round treetops on top.
func _tree_profile(rng: RandomNumberGenerator) -> PackedVector2Array:
	var noise := _ring_noise(rng.randi(), 6.0)
	var pts := PackedVector2Array()
	var a := 0.0
	while a < 360.0:
		var ground := clampf(0.35 + noise.call(a) * 0.4, 0.15, 0.6)
		var tree_h := rng.randf_range(0.55, 1.0)
		if rng.randf() < 0.55:
			# Pine: one sharp tip.
			var w := rng.randf_range(0.5, 0.9)
			pts.append(Vector2(a, ground))
			pts.append(Vector2(a + w * 0.5, tree_h))
			a += w
		else:
			# Round tree: a flat-topped octagon-ish lump.
			var w := rng.randf_range(0.9, 1.6)
			var top := tree_h * 0.9
			pts.append(Vector2(a, ground))
			pts.append(Vector2(a + w * 0.12, top * 0.8))
			pts.append(Vector2(a + w * 0.35, top))
			pts.append(Vector2(a + w * 0.65, top))
			pts.append(Vector2(a + w * 0.88, top * 0.8))
			a += w
		# Sometimes a gap between trees.
		if rng.randf() < 0.15:
			pts.append(Vector2(a, ground * 0.8))
			a += rng.randf_range(0.6, 2.0)
	return _close(pts)


## 1D noise that wraps seamlessly at 360 degrees (sampled on a circle).
## `bumps` is roughly how many ups and downs go round the ring.
func _ring_noise(seed_value: int, bumps: float) -> Callable:
	var n := FastNoiseLite.new()
	n.seed = seed_value
	n.noise_type = FastNoiseLite.TYPE_SIMPLEX
	n.frequency = 1.0
	n.fractal_octaves = 2
	var r := bumps / TAU
	return func(deg: float) -> float:
		var t := deg_to_rad(deg)
		return n.get_noise_2d(cos(t) * r, sin(t) * r)


func _close(pts: PackedVector2Array) -> PackedVector2Array:
	# Drop anything that ran past 360, then end exactly on the start.
	while pts.size() > 1 and pts[pts.size() - 1].x >= 360.0:
		pts.remove_at(pts.size() - 1)
	pts.append(Vector2(360.0, pts[0].y))
	return pts


# --- Mesh ---------------------------------------------------------------

func _add_layer(layer_name: String, profile: PackedVector2Array, radius: float,
		height_deg: float, color: Color, depth_deg: float, base_haze: float,
		snow: bool) -> void:
	var top_scale := radius * tan(deg_to_rad(height_deg))
	var mid := -radius * tan(deg_to_rad(HAZE_BAND_DEGREES))
	var bottom := -radius * tan(deg_to_rad(depth_deg))
	var shade_rng := RandomNumberGenerator.new()
	shade_rng.seed = hash(layer_name) + random_seed

	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	# Alpha carries how much haze_color the shader mixes in.
	var c_top := Color(color.r, color.g, color.b, 0.0)
	var c_mid := Color(color.r, color.g, color.b, base_haze * 0.5)
	var c_bottom := Color(color.r, color.g, color.b, base_haze)
	# Facets sit a hair in front of the body so they always draw over it.
	var facet_r := radius * 0.998

	for i in profile.size() - 1:
		var p0 := profile[i]
		var p1 := profile[i + 1]
		var a0 := _ring_point(p0.x, radius)
		var a1 := _ring_point(p1.x, radius)
		var t0 := a0 + Vector3.UP * (p0.y * top_scale)
		var t1 := a1 + Vector3.UP * (p1.y * top_scale)
		var m0 := a0 + Vector3.UP * mid
		var m1 := a1 + Vector3.UP * mid
		var b0 := a0 + Vector3.UP * bottom
		var b1 := a1 + Vector3.UP * bottom

		# Solid body: outline down to a little under the horizon (where the
		# haze starts), then on down to the bottom.
		_quad(verts, colors, t0, t1, m1, m0, c_top, c_top, c_mid, c_mid)
		_quad(verts, colors, m0, m1, b1, b0, c_mid, c_mid, c_bottom, c_bottom)

		# Facet: a triangle hanging off each slope, lit if the slope rises
		# (light from the left), shaded if it falls. Its third corner is
		# under the high end, a bit below the low end, which gives the
		# split-down-the-middle low-poly look on every peak.
		if is_equal_approx(p0.y, p1.y):
			continue
		var rising := p1.y > p0.y
		var k := (LIT if rising else SHADE) * shade_rng.randf_range(0.96, 1.04)
		var fc := Color(color.r * k, color.g * k, color.b * k, 0.0)
		var hi := p1 if rising else p0
		var lo := p0 if rising else p1
		var foot_h := lo.y - (hi.y - lo.y) * 0.35
		var f_t0 := _ring_point(p0.x, facet_r) + Vector3.UP * (p0.y * top_scale)
		var f_t1 := _ring_point(p1.x, facet_r) + Vector3.UP * (p1.y * top_scale)
		var foot := _ring_point(hi.x, facet_r) + Vector3.UP * (foot_h * top_scale)
		_tri(verts, colors, f_t0, f_t1, foot, fc, fc, fc)

		if snow:
			_add_snow(verts, colors, p0, p1, radius * 0.996, top_scale, k)

	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_COLOR] = colors
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	mesh.surface_set_material(0, _material)
	# The ring is huge and moves with the camera; never cull it.
	mesh.custom_aabb = AABB(Vector3(-radius * 1.1, bottom * 1.1, -radius * 1.1),
			Vector3(radius * 2.2, top_scale - bottom * 1.1 + 1.0, radius * 2.2))

	var mi := MeshInstance3D.new()
	mi.name = layer_name
	mi.mesh = mesh
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi, false, Node.INTERNAL_MODE_BACK)
	_layers.append(mi)


## A light cap on the upper part of a slope, for peaks above 75% height.
func _add_snow(verts: PackedVector3Array, colors: PackedColorArray, p0: Vector2,
		p1: Vector2, radius: float, top_scale: float, k: float) -> void:
	const LINE := 0.72
	var hi := p0 if p0.y > p1.y else p1
	var lo := p1 if p0.y > p1.y else p0
	if hi.y < 0.8 or is_equal_approx(hi.y, lo.y):
		return
	# Where along the slope it crosses the snow line (jagged a bit).
	var line := maxf(LINE, lo.y) + (hi.y - LINE) * 0.15
	var t := (line - lo.y) / (hi.y - lo.y)
	var a_line := lerpf(lo.x, hi.x, t)
	var peak := _ring_point(hi.x, radius) + Vector3.UP * (hi.y * top_scale)
	var on_slope := _ring_point(a_line, radius) + Vector3.UP * (line * top_scale)
	# Down the middle under the peak, slightly lower than the slope point.
	var under := _ring_point(hi.x, radius) + Vector3.UP * ((line - (hi.y - line) * 0.4) * top_scale)
	var s := 0.97 * k
	var c := Color(s, s, s * 1.03, 0.1)
	if hi.x > lo.x:
		_tri(verts, colors, peak, on_slope, under, c, c, c)
	else:
		_tri(verts, colors, peak, under, on_slope, c, c, c)


func _ring_point(deg: float, radius: float) -> Vector3:
	var t := deg_to_rad(deg)
	return Vector3(sin(t) * radius, 0.0, -cos(t) * radius)


func _quad(verts: PackedVector3Array, colors: PackedColorArray, a: Vector3,
		b: Vector3, c: Vector3, d: Vector3, ca: Color, cb: Color, cc: Color,
		cd: Color) -> void:
	_tri(verts, colors, a, b, c, ca, cb, cc)
	_tri(verts, colors, a, c, d, ca, cc, cd)


func _tri(verts: PackedVector3Array, colors: PackedColorArray, a: Vector3,
		b: Vector3, c: Vector3, ca: Color, cb: Color, cc: Color) -> void:
	verts.append(a)
	verts.append(b)
	verts.append(c)
	colors.append(ca)
	colors.append(cb)
	colors.append(cc)
