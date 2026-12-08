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

@export_group("Far range")
## A second, paler mountain range behind the main one.
@export var far_range_enabled: bool = true:
	set(v):
		far_range_enabled = v
		_queue_rebuild()
@export var far_range_radius: float = 1900.0:
	set(v):
		far_range_radius = v
		_queue_rebuild()
@export_range(0.5, 40.0) var far_range_height_degrees: float = 21.0:
	set(v):
		far_range_height_degrees = v
		_queue_rebuild()
@export var far_range_color: Color = Color(0.64, 0.68, 0.80):
	set(v):
		far_range_color = v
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
@export_range(0.5, 30.0) var hills_height_degrees: float = 5.0:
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

@export_group("Fields and roads")
## Patchwork farmland in front of the treeline, below the horizon, with
## a winding road and a few farmhouses.
@export var fields_enabled: bool = true:
	set(v):
		fields_enabled = v
		_queue_rebuild()
@export var fields_radius: float = 650.0:
	set(v):
		fields_radius = v
		_queue_rebuild()
## Colours the field patches pick from.
@export var field_colors: PackedColorArray = PackedColorArray([
		Color(0.44, 0.58, 0.36), Color(0.52, 0.62, 0.38), Color(0.62, 0.62, 0.42),
		Color(0.40, 0.54, 0.34), Color(0.56, 0.56, 0.40), Color(0.48, 0.60, 0.42)]):
	set(v):
		field_colors = v
		_queue_rebuild()
## Roads through the fields and winding up the hills.
@export var roads_enabled: bool = true:
	set(v):
		roads_enabled = v
		_queue_rebuild()
## Winding roads drawn on the hills.
@export_range(0, 12) var hill_road_count: int = 5:
	set(v):
		hill_road_count = v
		_queue_rebuild()
@export var road_color: Color = Color(0.40, 0.40, 0.42):
	set(v):
		road_color = v
		_queue_rebuild()
@export_range(0, 60) var farmhouse_count: int = 24:
	set(v):
		farmhouse_count = v
		_queue_rebuild()

## Haze fades in over this many degrees under the horizon.
const HAZE_BAND_DEGREES := 4.0
## Lit and shadow side brightness of each slope.
const LIT := 1.08
const SHADE := 0.80
## How much of the haze colour the bottom of each layer gets (farther
## layers are hazier).
const FAR_RANGE_HAZE := 0.85
const MOUNTAINS_HAZE := 0.6
const HILLS_HAZE := 0.45
const TREES_HAZE := 0.3
## How far below the horizon each layer reaches, in degrees. The treeline
## goes a long way down so it also covers the empty space below the
## horizon past the ends of the street.
const FAR_RANGE_DEPTH := 6.0
const MOUNTAINS_DEPTH := 6.0
const HILLS_DEPTH := 8.0
const TREES_DEPTH := 60.0
## Field rows, in degrees below the horizon (top of first row to bottom of
## last). Rows get taller lower down, like ground seen in perspective.
const FIELD_ROWS := [0.12, 0.7, 1.6, 3.0, 5.0, 8.5, 13.0]
const FIELDS_DEPTH := 60.0
const FIELDS_HAZE := 0.4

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
	if far_range_enabled:
		rng.seed = random_seed * 1013 + 5
		_add_layer("FarRange", _mountain_profile(rng), far_range_radius,
				far_range_height_degrees, far_range_color, FAR_RANGE_DEPTH,
				FAR_RANGE_HAZE, mountains_snow)
	if mountains_enabled:
		rng.seed = random_seed * 1013 + 1
		_add_layer("Mountains", _mountain_profile(rng), mountains_radius,
				mountains_height_degrees, mountains_color, MOUNTAINS_DEPTH, MOUNTAINS_HAZE,
				mountains_snow)
	if hills_enabled:
		rng.seed = random_seed * 1013 + 2
		var hills := _hill_profile(rng)
		_add_layer("Hills", hills, hills_radius,
				hills_height_degrees, hills_color, HILLS_DEPTH, HILLS_HAZE, false)
		if roads_enabled and hill_road_count > 0:
			_add_hill_roads(hills, rng)
	if trees_enabled:
		rng.seed = random_seed * 1013 + 3
		_add_layer("Treeline", _tree_profile(rng), trees_radius,
				trees_height_degrees, trees_color, TREES_DEPTH, TREES_HAZE, false)
	if fields_enabled:
		rng.seed = random_seed * 1013 + 4
		_add_fields(rng)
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

	_add_mesh(layer_name, verts, colors, radius, top_scale, bottom)


func _add_mesh(layer_name: String, verts: PackedVector3Array,
		colors: PackedColorArray, radius: float, top: float, bottom: float) -> void:
	if verts.is_empty():
		return
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_COLOR] = colors
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	mesh.surface_set_material(0, _material)
	# The ring is huge and moves with the camera; never cull it.
	mesh.custom_aabb = AABB(Vector3(-radius * 1.1, bottom * 1.1, -radius * 1.1),
			Vector3(radius * 2.2, top - bottom * 1.1 + 1.0, radius * 2.2))

	var mi := MeshInstance3D.new()
	mi.name = layer_name
	mi.mesh = mesh
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi, false, Node.INTERNAL_MODE_BACK)
	_layers.append(mi)


# --- Roads, fields and farmhouses ---------------------------------------

## Height (0..1) of a profile at an angle, by straight-line interpolation.
func _profile_at(profile: PackedVector2Array, deg: float) -> float:
	deg = fposmod(deg, 360.0)
	for i in profile.size() - 1:
		if deg <= profile[i + 1].x:
			var span := profile[i + 1].x - profile[i].x
			var t := 0.0 if span <= 0.0 else (deg - profile[i].x) / span
			return lerpf(profile[i].y, profile[i + 1].y, t)
	return profile[0].y


## Thin roads that wind up across the hill faces and back down.
func _add_hill_roads(profile: PackedVector2Array, rng: RandomNumberGenerator) -> void:
	var radius := hills_radius * 0.997
	var top_scale := hills_radius * tan(deg_to_rad(hills_height_degrees))
	var width := top_scale * 0.07
	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	var c := Color(road_color.r, road_color.g, road_color.b, HILLS_HAZE * 0.3)
	for r in hill_road_count:
		var start := rng.randf_range(0.0, 360.0)
		var length := rng.randf_range(14.0, 30.0)
		var turns := rng.randi_range(1, 3)
		var peak := rng.randf_range(0.5, 0.8)
		var steps := int(length / 0.4)
		var prev_a := 0.0
		var prev_h := 0.0
		for i in steps + 1:
			var s := float(i) / steps
			var a := start + s * length
			# Climbs and drops `turns` times, staying under the hilltop.
			var f := lerpf(0.05, peak, 0.5 - 0.5 * cos(s * TAU * turns))
			var h := _profile_at(profile, a) * f * top_scale
			if i > 0:
				var p0 := _ring_point(prev_a, radius)
				var p1 := _ring_point(a, radius)
				_quad(verts, colors,
						p0 + Vector3.UP * (prev_h + width * 0.5), p1 + Vector3.UP * (h + width * 0.5),
						p1 + Vector3.UP * (h - width * 0.5), p0 + Vector3.UP * (prev_h - width * 0.5),
						c, c, c, c)
			prev_a = a
			prev_h = h
	_add_mesh("HillRoads", verts, colors, radius, top_scale, 0.0)


## Patchwork fields below the horizon, a winding road through them and
## little farmhouses beside it. Sits in front of the treeline.
func _add_fields(rng: RandomNumberGenerator) -> void:
	var radius := fields_radius
	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	var rows: Array = FIELD_ROWS
	var depth := func(deg: float) -> float:
		return -radius * tan(deg_to_rad(deg))

	# Field patches, row by row. Upper (farther) rows are hazier.
	var palette := field_colors if not field_colors.is_empty() \
			else PackedColorArray([fields_base_color()])
	for r in rows.size() - 1:
		var y0: float = depth.call(rows[r])
		var y1: float = depth.call(rows[r + 1])
		var haze := FIELDS_HAZE * (1.0 - float(r) / (rows.size() - 1))
		var a := rng.randf_range(0.0, 4.0)
		var first := a
		while a < first + 360.0:
			var w := minf(rng.randf_range(5.0, 16.0) / (1.0 + r * 0.2), first + 360.0 - a)
			var base: Color = palette[rng.randi() % palette.size()]
			var k := rng.randf_range(0.97, 1.03)
			var c := Color(base.r * k, base.g * k, base.b * k, haze)
			_ring_quad(verts, colors, a, a + w, y0, y1, radius, c)
			a += w
	# Plain ground below the last row, down out of sight.
	var g := field_colors[0] if not field_colors.is_empty() else fields_base_color()
	var gc := Color(g.r * 0.85, g.g * 0.85, g.b * 0.85, 0.0)
	_ring_quad(verts, colors, 0.0, 360.0, depth.call(rows[rows.size() - 1]),
			depth.call(FIELDS_DEPTH), radius, gc, 3.0)

	if roads_enabled:
		_add_field_road(verts, colors, rng, radius * 0.998)
	_add_mesh("Fields", verts, colors, radius, 0.0, depth.call(FIELDS_DEPTH))


func fields_base_color() -> Color:
	return Color(0.42, 0.58, 0.32)


## Quad between two angles and two heights, split into chunks of at most
## `step` degrees so it follows the ring's curve.
func _ring_quad(verts: PackedVector3Array, colors: PackedColorArray, a0: float,
		a1: float, y0: float, y1: float, radius: float, c: Color, step: float = 3.0) -> void:
	var n := maxi(1, ceili((a1 - a0) / step))
	for i in n:
		var s0 := lerpf(a0, a1, float(i) / n)
		var s1 := lerpf(a0, a1, float(i + 1) / n)
		var p0 := _ring_point(s0, radius)
		var p1 := _ring_point(s1, radius)
		_quad(verts, colors, p0 + Vector3.UP * y0, p1 + Vector3.UP * y0,
				p1 + Vector3.UP * y1, p0 + Vector3.UP * y1, c, c, c, c)


## One road weaving all the way round through the fields, plus farmhouses
## along it.
func _add_field_road(verts: PackedVector3Array, colors: PackedColorArray,
		rng: RandomNumberGenerator, radius: float) -> void:
	var noise := _ring_noise(rng.randi(), 9.0)
	var road_deg := func(a: float) -> float:
		# Degrees below the horizon: wanders between the upper rows.
		return clampf(1.6 + noise.call(a) * 2.4, 0.35, 4.5)
	var y := func(deg: float) -> float:
		return -radius * tan(deg_to_rad(deg))
	var step := 0.5
	var a := 0.0
	while a < 360.0:
		var d0: float = road_deg.call(a)
		var d1: float = road_deg.call(a + step)
		# Wider when lower (closer), like perspective.
		var w0 := 0.10 + d0 * 0.05
		var w1 := 0.10 + d1 * 0.05
		var haze := FIELDS_HAZE * clampf(1.0 - d0 / 4.0, 0.0, 1.0) * 0.7
		var c := Color(road_color.r, road_color.g, road_color.b, haze)
		var p0 := _ring_point(a, radius)
		var p1 := _ring_point(a + step, radius)
		_quad(verts, colors,
				p0 + Vector3.UP * y.call(d0 - w0), p1 + Vector3.UP * y.call(d1 - w1),
				p1 + Vector3.UP * y.call(d1 + w1), p0 + Vector3.UP * y.call(d0 + w0),
				c, c, c, c)
		a += step

	# Farmhouses: white walls, red or brown roofs, standing by the road.
	var house_r := radius * 0.998
	for i in farmhouse_count:
		var ha := rng.randf_range(0.0, 360.0)
		var d: float = road_deg.call(ha) - 0.12
		var base_y: float = y.call(d)
		var size := (0.35 + d * 0.12) * rng.randf_range(0.8, 1.3)
		var w := size * rng.randf_range(0.9, 1.6)
		var wall_h := radius * tan(deg_to_rad(size * 0.45))
		var roof_h := radius * tan(deg_to_rad(size * 0.35))
		var haze := FIELDS_HAZE * clampf(1.0 - d / 4.0, 0.0, 1.0) * 0.7
		var wall := Color(0.86, 0.84, 0.78, haze)
		var roof_base := Color(0.62, 0.24, 0.20) if rng.randf() < 0.6 else Color(0.42, 0.30, 0.24)
		var roof := Color(roof_base.r, roof_base.g, roof_base.b, haze)
		var l := _ring_point(ha, house_r)
		var r := _ring_point(ha + w, house_r)
		var m := _ring_point(ha + w * 0.5, house_r)
		_quad(verts, colors, l + Vector3.UP * (base_y + wall_h), r + Vector3.UP * (base_y + wall_h),
				r + Vector3.UP * base_y, l + Vector3.UP * base_y, wall, wall, wall, wall)
		var eave := 0.08 * w
		var le := _ring_point(ha - eave, house_r)
		var re := _ring_point(ha + w + eave, house_r)
		_tri(verts, colors, le + Vector3.UP * (base_y + wall_h), m + Vector3.UP * (base_y + wall_h + roof_h),
				re + Vector3.UP * (base_y + wall_h), roof, roof, roof)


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
