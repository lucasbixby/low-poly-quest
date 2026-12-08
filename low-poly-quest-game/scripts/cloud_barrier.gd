@tool
extends Node3D
class_name CloudBarrier

## A thick bank of big low-poly clouds all round the rolling cylinder,
## starting just past where the street curves away and stretching out to
## the horizon landscape. It hides the empty space below and beyond the
## street, so when the camera rises (the overhead Vespa view) you look
## down onto a sea of clouds instead of the bottom of the landscape.
##
## The clouds stay put in the world (the street's horizon is always in
## the same place relative to the player), around this node's origin,
## which should be the cylinder's centre (the scene origin). They're
## arranged in an annulus seen from above, lower near the cylinder and
## rising toward the far edge so their tops meet the landscape near the
## horizon. Same cloud shapes and material as CloudRing; DayNightCycle
## tints them through `tint`.
##
## @tool script: also shows in the editor, rebuilt on load, not saved.

@export_group("Layout")
## Clouds in the bank.
@export var cloud_count: int = 420:
	set(v):
		cloud_count = max(v, 0)
		_queue_rebuild()
## Horizontal distance from the cylinder's centre where the bank starts.
## The road is about 41 m from the axis and the houses about 96 m, so
## this starts just past the curve of the street.
@export var inner_radius: float = 75.0:
	set(v):
		inner_radius = v
		_queue_rebuild()
## Where the bank ends (the treeline/fields of HorizonLandscape are
## 650 m+ from the camera).
@export var outer_radius: float = 520.0:
	set(v):
		outer_radius = v
		_queue_rebuild()
## Cloud heights (centre, metres; the street top is at about y = 41).
## Near the inner edge clouds sit around `inner_height`, rising to
## `outer_height` at the outer edge.
@export var inner_height: float = -28.0:
	set(v):
		inner_height = v
		_queue_rebuild()
@export var outer_height: float = -22.0:
	set(v):
		outer_height = v
		_queue_rebuild()
## Random up/down spread around that height.
@export var height_jitter: float = 8.0:
	set(v):
		height_jitter = v
		_queue_rebuild()
## Cloud size range (1 = about 40 m long, 18 m tall).
@export var size_min: float = 1.2:
	set(v):
		size_min = v
		_queue_rebuild()
@export var size_max: float = 2.6:
	set(v):
		size_max = v
		_queue_rebuild()

## A bumpy low-poly cloud "floor" under the puffy clouds, so there are
## no gaps to see through between them.
@export var floor_enabled: bool = true:
	set(v):
		floor_enabled = v
		_queue_rebuild()
## Height of the cloud floor (metres).
@export var floor_height: float = -32.0:
	set(v):
		floor_height = v
		_queue_rebuild()
## How far past `outer_radius` the floor reaches.
@export var floor_margin: float = 120.0:
	set(v):
		floor_margin = v
		_queue_rebuild()

@export_group("Shapes")
@export_range(1, 8) var variants: int = 5:
	set(v):
		variants = v
		_queue_rebuild()
## Change for a different (but repeatable) bank of clouds.
@export var random_seed: int = 33:
	set(v):
		random_seed = v
		_queue_rebuild()
@export var material: Material = preload("res://assets/world/clouds/cloud_material.tres"):
	set(v):
		material = v
		_queue_rebuild()

@export_group("Look")
## Nearly solid, so little shows through the bank.
@export_range(0.0, 1.0) var opacity: float = 0.95:
	set(v):
		opacity = clampf(v, 0.0, 1.0)
		for mmi in _instances:
			mmi.set_instance_shader_parameter("opacity", opacity)
## Colours of the bank's tops and sides, a little greyer than the
## plain cloud material so it matches the sky clouds overhead.
@export var top_color: Color = Color(0.86, 0.89, 0.95):
	set(v):
		top_color = v
		_queue_rebuild()
@export var mid_color: Color = Color(0.74, 0.79, 0.88):
	set(v):
		mid_color = v
		_queue_rebuild()
## Colour the clouds are multiplied by. DayNightCycle sets this.
@export var tint: Color = Color.WHITE:
	set(v):
		tint = v
		for mmi in _instances:
			mmi.set_instance_shader_parameter("tint", tint)

var _instances: Array[GeometryInstance3D] = []
var _rebuild_queued := false


func _ready() -> void:
	_rebuild()


func _queue_rebuild() -> void:
	if not is_inside_tree() or _rebuild_queued:
		return
	_rebuild_queued = true
	_rebuild.call_deferred()


func _rebuild() -> void:
	_rebuild_queued = false
	for mmi in _instances:
		remove_child(mmi)
		mmi.queue_free()
	_instances.clear()

	var rng := RandomNumberGenerator.new()
	rng.seed = random_seed
	var meshes: Array[ArrayMesh] = []
	var transforms: Array = []
	for i in variants:
		meshes.append(CloudRing.make_cloud_mesh(rng))
		transforms.append([])

	var area_in := inner_radius * inner_radius
	var area_out := outer_radius * outer_radius
	for i in cloud_count:
		# Even coverage by area, so the outer part isn't sparse.
		var d := sqrt(rng.randf_range(area_in, area_out))
		var az := rng.randf_range(0.0, TAU)
		var t := inverse_lerp(inner_radius, outer_radius, d)
		var y := lerpf(inner_height, outer_height, t) + rng.randf_range(-1.0, 1.0) * height_jitter
		# Bigger farther out, where they're seen smaller.
		var s := rng.randf_range(size_min, size_max) * lerpf(1.0, 1.5, t)
		var yaw := az + PI * 0.5 + rng.randf_range(-0.6, 0.6)
		var b := Basis(Vector3.UP, yaw).scaled(Vector3(s, s * 0.7, s))
		var pos := Vector3(sin(az) * d, y, cos(az) * d)
		transforms[i % variants].append(Transform3D(b, pos))

	var mat := CloudRing.layered_material(_bank_material())
	for i in variants:
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = meshes[i]
		mm.instance_count = transforms[i].size()
		for k in transforms[i].size():
			mm.set_instance_transform(k, transforms[i][k])
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "CloudBarrier%d" % i
		mmi.multimesh = mm
		mmi.material_override = mat
		mmi.set_instance_shader_parameter("opacity", opacity)
		mmi.set_instance_shader_parameter("tint", tint)
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mmi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
		add_child(mmi, false, Node.INTERNAL_MODE_BACK)
		_instances.append(mmi)

	if floor_enabled:
		var fl := MeshInstance3D.new()
		fl.name = "CloudFloor"
		fl.mesh = _make_floor(rng)
		fl.material_override = mat
		fl.set_instance_shader_parameter("opacity", opacity)
		fl.set_instance_shader_parameter("tint", tint)
		fl.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		fl.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
		add_child(fl, false, Node.INTERNAL_MODE_BACK)
		_instances.append(fl)


## The sky clouds are mostly seen from below (grey-blue undersides),
## while the bank is seen from above, where the plain material is all
## bright white tops. This copy tones the tops down and strengthens the
## facets and billow detail so both read as the same kind of cloud.
func _bank_material() -> Material:
	if not (material is ShaderMaterial):
		return material
	var m: ShaderMaterial = material.duplicate()
	m.set_shader_parameter("top_color", top_color)
	m.set_shader_parameter("mid_color", mid_color)
	m.set_shader_parameter("facet_contrast", 0.4)
	m.set_shader_parameter("detail_strength", 0.55)
	return m


## A flat-shaded, bumpy disc with a hole for the cylinder.
func _make_floor(rng: RandomNumberGenerator) -> ArrayMesh:
	var noise := FastNoiseLite.new()
	noise.seed = rng.randi()
	noise.frequency = 0.012
	var segs := 120
	var radii: Array[float] = []
	var r := inner_radius * 0.8
	var r_end := outer_radius + floor_margin
	while r < r_end:
		radii.append(r)
		r += clampf(r * 0.12, 10.0, 45.0)
	radii.append(r_end)

	var rows: Array = []
	for ri in radii.size():
		var row := PackedVector3Array()
		for si in segs:
			var a := TAU * (si + (0.5 if ri % 2 == 1 else 0.0)) / segs
			var rr := radii[ri] + rng.randf_range(-0.25, 0.25) * (radii[mini(ri + 1, radii.size() - 1)] - radii[ri])
			if ri == 0 or ri == radii.size() - 1:
				rr = radii[ri]
			var x := sin(a) * rr
			var z := cos(a) * rr
			var h := floor_height + noise.get_noise_2d(x, z) * 9.0 + rng.randf_range(-1.5, 1.5)
			row.append(Vector3(x, h, z))
		rows.append(row)

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for ri in rows.size() - 1:
		var a: PackedVector3Array = rows[ri]
		var b: PackedVector3Array = rows[ri + 1]
		for si in segs:
			var sn := (si + 1) % segs
			_floor_tri(st, a[si], b[si], a[sn])
			_floor_tri(st, a[sn], b[si], b[sn])
	return st.commit()


func _floor_tri(st: SurfaceTool, p0: Vector3, p1: Vector3, p2: Vector3) -> void:
	var n := (p1 - p0).cross(p2 - p0).normalized()
	# Godot's front faces wind clockwise seen from the front; make every
	# triangle face up.
	if n.y > 0.0:
		var t := p1
		p1 = p2
		p2 = t
	else:
		n = -n
	for p in [p0, p1, p2]:
		st.set_normal(n)
		# The cloud shader shades by UV.y (0 = underside, 1 = top): keep
		# the floor in the bright top range, a touch darker in the dips.
		st.set_uv(Vector2(0.0, clampf(0.6 + (p.y - floor_height) / 25.0, 0.35, 0.95)))
		st.add_vertex(p)
