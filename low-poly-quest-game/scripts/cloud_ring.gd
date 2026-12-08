@tool
extends Node3D
class_name CloudRing

## A ring of low-poly cumulus clouds over the top half of the rolling
## cylinder.
##
## Each cloud has a fixed spot on a full ring concentric with the track's
## axis (local X), well above the tallest houses, and turns with the
## track's roll and sideways shift, so it passes overhead as you walk and
## every place on the street always has the same sky above it. Only the
## top half of the ring is shown: clouds shrink away as they roll toward
## the bottom and grow back as they come up over the far horizon.
##
## The cloud shapes are generated here from clusters of jittered
## icospheres with flat-shaded faces and a squashed, flat-ish base. All
## clouds share a few mesh variants and one material, drawn with one
## MultiMesh per variant, so the whole ring is a handful of draw calls.
## The look (white tops, grey-blue undersides, billow detail) comes from
## assets/world/clouds/cloud.gdshader and cloud_detail.png, cut from the
## sky reference photo.
##
## Put this node next to CylinderTrack (not under it) at the same origin.
## It's a @tool script, so the clouds also show in the editor; they're
## rebuilt on load and aren't saved into the scene.

@export var track: CylinderTrack

@export_group("Layout")
## Clouds on the ring.
@export var cloud_count: int = 90:
	set(v):
		cloud_count = max(v, 0)
		_queue_rebuild()
## Distance of each cloud's base from the track axis. The tallest houses
## reach about 96 m from the axis, so the default keeps clear of them.
@export var radius_min: float = 135.0:
	set(v):
		radius_min = v
		_queue_rebuild()
@export var radius_max: float = 175.0:
	set(v):
		radius_max = v
		_queue_rebuild()
## How much of the ring shows clouds, in degrees, centered on straight
## up. 230 = the top half plus a margin on each side, where the clouds
## shrink away (see end_fade_degrees).
@export_range(60.0, 360.0) var arc_degrees: float = 230.0:
	set(v):
		arc_degrees = v
		_queue_rebuild()
## Over this many degrees at each end of the shown arc, clouds shrink
## to nothing (or grow in). Clouds far to the left/right of the street
## are past the cylinder's ends, where nothing hides them, so they
## need to fade rather than just switch off.
@export_range(0.0, 90.0) var end_fade_degrees: float = 40.0
## How far along the axis (left/right of the street) clouds spread.
@export var spread_x: float = 170.0:
	set(v):
		spread_x = v
		_queue_rebuild()
## Cloud size range (1 = about 40 m long, 18 m tall).
@export var size_min: float = 0.8:
	set(v):
		size_min = v
		_queue_rebuild()
@export var size_max: float = 2.0:
	set(v):
		size_max = v
		_queue_rebuild()

@export_group("Shapes")
## Different cloud meshes to generate; clouds pick one each.
@export_range(1, 8) var variants: int = 4:
	set(v):
		variants = v
		_queue_rebuild()
## Change for a different (but repeatable) set of clouds.
@export var random_seed: int = 7:
	set(v):
		random_seed = v
		_queue_rebuild()
@export var material: Material = preload("res://assets/world/clouds/cloud_material.tres"):
	set(v):
		material = v
		_queue_rebuild()

@export_group("Look")
## 1 = solid clouds, lower = more see-through. Only the front of each
## cloud is drawn, so the puffs inside a cloud don't stack up into
## darker patches.
@export_range(0.0, 1.0) var opacity: float = 0.8:
	set(v):
		opacity = clampf(v, 0.0, 1.0)
		for mmi in _instances:
			mmi.set_instance_shader_parameter("opacity", opacity)
## Colour the clouds are multiplied by (white = plain daylight).
## DayNightCycle sets this as the day goes on.
@export var tint: Color = Color.WHITE:
	set(v):
		tint = v
		for mmi in _instances:
			mmi.set_instance_shader_parameter("tint", tint)

@export_group("Motion")
## 1 = clouds roll exactly with the world, like they're fixed to it.
## Lower values make them lag behind, which reads as being farther away.
@export var roll_follow: float = 1.0
## Slow drift along the ring on their own, in degrees per second.
@export var drift_degrees_per_second: float = 0.0
## Follow the track's sideways shift (1 = fully).
@export var shift_follow: float = 1.0

var _clouds: Array[Dictionary] = []
var _multimeshes: Array[MultiMesh] = []
var _instances: Array[MultiMeshInstance3D] = []
var _drift: float = 0.0
var _rebuild_queued := false
var _last_roll := INF

func _ready() -> void:
	_rebuild()

func _queue_rebuild() -> void:
	if not is_inside_tree() or _rebuild_queued:
		return
	_rebuild_queued = true
	_rebuild.call_deferred()

func _process(delta: float) -> void:
	if _clouds.is_empty():
		return
	if not Engine.is_editor_hint():
		_drift += deg_to_rad(drift_degrees_per_second) * delta
	var roll := _drift
	if track != null:
		roll += _track_roll() * roll_follow
		position.x = track.position.x * shift_follow
	if is_equal_approx(roll, _last_roll):
		return
	_last_roll = roll
	_place_clouds(roll)

func _rebuild() -> void:
	_rebuild_queued = false
	for child in get_children():
		if child.has_meta("cloud_ring_generated"):
			remove_child(child)
			child.queue_free()
	_clouds.clear()
	_multimeshes.clear()
	_instances.clear()
	_last_roll = INF

	var rng := RandomNumberGenerator.new()
	rng.seed = random_seed
	var counts: Array[int] = []
	var meshes: Array[ArrayMesh] = []
	for i in variants:
		meshes.append(make_cloud_mesh(rng))
		counts.append(0)

	for i in cloud_count:
		var variant := i % variants
		# Even spacing around the ring with jitter, so there are no big gaps.
		var t := (float(i) + rng.randf_range(0.1, 0.9)) / float(max(cloud_count, 1))
		_clouds.append({
			"variant": variant,
			"slot": counts[variant],
			"angle": lerpf(-PI, PI, t),
			"radius": rng.randf_range(radius_min, radius_max),
			"x": rng.randf_range(-spread_x, spread_x),
			# Mostly lined up with the street, like clouds on one wind.
			"yaw": rng.randf_range(-0.35, 0.35) + (PI if rng.randf() < 0.5 else 0.0),
			"scale": rng.randf_range(size_min, size_max),
		})
		counts[variant] += 1

	for i in variants:
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = meshes[i]
		mm.instance_count = counts[i]
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "Clouds%d" % i
		mmi.multimesh = mm
		mmi.material_override = _layered_material()
		mmi.set_instance_shader_parameter("opacity", opacity)
		mmi.set_instance_shader_parameter("tint", tint)
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mmi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
		mmi.set_meta("cloud_ring_generated", true)
		add_child(mmi)
		_multimeshes.append(mm)
		_instances.append(mmi)

	var roll := _drift
	if track != null:
		roll += _track_roll() * roll_follow
	_place_clouds(roll)

## The cloud material with a depth-only pass in front of it, so the
## see-through clouds only show their front surface. The depth pass
## sorts first (render_priority -1), so every cloud's depth is in place
## before any cloud's colour is blended.
func _layered_material() -> Material:
	return layered_material(material)

## `mat` with a depth-only pass in front of it (also used by DistantClouds).
static func layered_material(mat: Material) -> Material:
	if mat == null:
		return null
	var depth := ShaderMaterial.new()
	depth.shader = preload("res://assets/world/clouds/cloud_depth.gdshader")
	depth.render_priority = -1
	depth.next_pass = mat
	return depth

## The track's roll about its X axis, read straight from its basis
## (-180..180 degrees, no Euler-angle surprises).
func _track_roll() -> float:
	var y := track.basis.y
	return atan2(y.z, y.y)

func _place_clouds(roll: float) -> void:
	var half_arc := deg_to_rad(arc_degrees) * 0.5
	for c in _clouds:
		var a: float = wrapf(c.angle + roll, -PI, PI)
		var size: float = c.scale
		if arc_degrees < 360.0:
			var fade := maxf(deg_to_rad(end_fade_degrees), 0.0001)
			size *= smoothstep(0.0, 1.0, (half_arc - absf(a)) / fade)
		var around := Basis(Vector3.RIGHT, a)
		var b := around * Basis(Vector3.UP, c.yaw).scaled(Vector3.ONE * maxf(size, 0.0001))
		var origin := around * Vector3(c.x, c.radius, 0.0)
		_multimeshes[c.variant].set_instance_transform(c.slot, Transform3D(b, origin))

# --- Mesh generation -------------------------------------------------------

## One cumulus: a row of puffs, biggest in the middle, with a flattened
## base. Faces are flat-shaded (no shared normals) for the low-poly look.
## UV.y holds 0 at the base and 1 at the top for the shader's shading.
static func make_cloud_mesh(rng: RandomNumberGenerator) -> ArrayMesh:
	var base_len := 40.0
	var puff_count := rng.randi_range(6, 9)
	var tris: Array[Vector3] = []
	for p in puff_count:
		var u := (float(p) / float(puff_count - 1)) * 2.0 - 1.0  # -1..1 along the cloud
		u += rng.randf_range(-0.12, 0.12)
		var r := lerpf(10.0, 4.5, abs(u)) * rng.randf_range(0.8, 1.15)
		var center := Vector3(
			u * base_len * 0.42,
			r * rng.randf_range(0.25, 0.6),
			rng.randf_range(-5.0, 5.0))
		# A few smaller puffs on top give the cauliflower crown.
		_add_puff(tris, center, r, rng)
		if r > 7.0 and rng.randf() < 0.8:
			var top := center + Vector3(rng.randf_range(-3, 3), r * 0.7, rng.randf_range(-3, 3))
			_add_puff(tris, top, r * rng.randf_range(0.5, 0.7), rng)

	var max_y := 0.01
	for v in tris:
		max_y = max(max_y, v.y)

	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var uvs := PackedVector2Array()
	verts.resize(tris.size())
	normals.resize(tris.size())
	uvs.resize(tris.size())
	for i in range(0, tris.size(), 3):
		var a := tris[i]
		var b := tris[i + 1]
		var c := tris[i + 2]
		var n := (c - a).cross(b - a).normalized()
		for k in 3:
			var v := tris[i + k]
			verts[i + k] = v
			normals[i + k] = n
			uvs[i + k] = Vector2(0.0, clampf(v.y / max_y, 0.0, 1.0))

	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh

## Adds a jittered, once-subdivided icosahedron (80 triangles). Anything
## below the cloud's base is squashed nearly flat.
static func _add_puff(tris: Array[Vector3], center: Vector3, radius: float, rng: RandomNumberGenerator) -> void:
	var sphere := _icosphere()
	var pts: Array[Vector3] = sphere[0]
	var faces: PackedInt32Array = sphere[1]
	var moved := PackedVector3Array()
	moved.resize(pts.size())
	for i in pts.size():
		var v := center + pts[i] * radius * rng.randf_range(0.86, 1.12)
		if v.y < 0.0:
			v.y *= 0.12
		moved[i] = v
	# The source triangles wind counter-clockwise; Godot treats clockwise
	# as front-facing, so swap two corners.
	for i in range(0, faces.size(), 3):
		tris.append(moved[faces[i]])
		tris.append(moved[faces[i + 2]])
		tris.append(moved[faces[i + 1]])

static var _ico_cache: Array = []

## Unit icosphere, subdivided once: [points, triangle indices].
static func _icosphere() -> Array:
	if not _ico_cache.is_empty():
		return _ico_cache
	var t := (1.0 + sqrt(5.0)) / 2.0
	var pts: Array[Vector3] = [
		Vector3(-1, t, 0), Vector3(1, t, 0), Vector3(-1, -t, 0), Vector3(1, -t, 0),
		Vector3(0, -1, t), Vector3(0, 1, t), Vector3(0, -1, -t), Vector3(0, 1, -t),
		Vector3(t, 0, -1), Vector3(t, 0, 1), Vector3(-t, 0, -1), Vector3(-t, 0, 1)]
	for i in pts.size():
		pts[i] = pts[i].normalized()
	var faces := PackedInt32Array([
		0, 11, 5, 0, 5, 1, 0, 1, 7, 0, 7, 10, 0, 10, 11,
		1, 5, 9, 5, 11, 4, 11, 10, 2, 10, 7, 6, 7, 1, 8,
		3, 9, 4, 3, 4, 2, 3, 2, 6, 3, 6, 8, 3, 8, 9,
		4, 9, 5, 2, 4, 11, 6, 2, 10, 8, 6, 7, 9, 8, 1])
	var mids := {}
	var out := PackedInt32Array()
	for i in range(0, faces.size(), 3):
		var a := faces[i]
		var b := faces[i + 1]
		var c := faces[i + 2]
		var ab := _midpoint(pts, mids, a, b)
		var bc := _midpoint(pts, mids, b, c)
		var ca := _midpoint(pts, mids, c, a)
		out.append_array([a, ab, ca, b, bc, ab, c, ca, bc, ab, bc, ca])
	_ico_cache = [pts, out]
	return _ico_cache

static func _midpoint(pts: Array[Vector3], mids: Dictionary, a: int, b: int) -> int:
	var key := Vector2i(min(a, b), max(a, b))
	if mids.has(key):
		return mids[key]
	pts.append(((pts[a] + pts[b]) * 0.5).normalized())
	mids[key] = pts.size() - 1
	return pts.size() - 1
