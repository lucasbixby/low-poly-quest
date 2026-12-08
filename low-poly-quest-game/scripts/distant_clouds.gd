@tool
extends Node3D
class_name DistantClouds

## A few big low-poly clouds sitting still near the horizon, far beyond
## the street.
##
## Unlike CloudRing (which rolls with the world as you walk), these never
## move: the whole group follows the camera's position, so they stay at
## the same spot in the sky like real far-away clouds. They use the same
## cloud shapes and material as CloudRing, and DayNightCycle tints them
## with the time of day.
##
## It's a @tool script, so they show in the editor; they're rebuilt on
## load and aren't saved into the scene.

@export_group("Layout")
## How many clouds around the horizon.
@export var cloud_count: int = 22:
	set(v):
		cloud_count = max(v, 0)
		_queue_rebuild()
## Distance from the camera. Keep it inside the sun's distance
## (DayNightCycle > Sun Distance, 1500 m) so the sun sets behind them.
@export var distance_min: float = 800.0:
	set(v):
		distance_min = v
		_queue_rebuild()
@export var distance_max: float = 1100.0:
	set(v):
		distance_max = v
		_queue_rebuild()
## Height of each cloud's base above the horizon, in degrees.
@export var elevation_min_degrees: float = 3.0:
	set(v):
		elevation_min_degrees = v
		_queue_rebuild()
@export var elevation_max_degrees: float = 13.0:
	set(v):
		elevation_max_degrees = v
		_queue_rebuild()
## Cloud size range (1 = about 40 m long, 18 m tall).
@export var size_min: float = 5.0:
	set(v):
		size_min = v
		_queue_rebuild()
@export var size_max: float = 10.0:
	set(v):
		size_max = v
		_queue_rebuild()
## Squash the clouds flatter (1 = same shape as the near clouds).
@export_range(0.3, 1.0) var height_scale: float = 0.6:
	set(v):
		height_scale = v
		_queue_rebuild()

@export_group("Shapes")
@export_range(1, 8) var variants: int = 4:
	set(v):
		variants = v
		_queue_rebuild()
## Change for a different (but repeatable) set of clouds.
@export var random_seed: int = 21:
	set(v):
		random_seed = v
		_queue_rebuild()
@export var material: Material = preload("res://assets/world/clouds/cloud_material.tres"):
	set(v):
		material = v
		_queue_rebuild()

@export_group("Look")
@export_range(0.0, 1.0) var opacity: float = 0.9:
	set(v):
		opacity = clampf(v, 0.0, 1.0)
		for mmi in _instances:
			mmi.set_instance_shader_parameter("opacity", opacity)
## Colour the clouds are multiplied by. DayNightCycle sets this.
@export var tint: Color = Color.WHITE:
	set(v):
		tint = v
		for mmi in _instances:
			mmi.set_instance_shader_parameter("tint", tint)

var _instances: Array[MultiMeshInstance3D] = []
var _rebuild_queued := false

func _ready() -> void:
	_rebuild()

func _queue_rebuild() -> void:
	if not is_inside_tree() or _rebuild_queued:
		return
	_rebuild_queued = true
	_rebuild.call_deferred()

func _process(_delta: float) -> void:
	if Engine.is_editor_hint():
		return
	var cam := get_viewport().get_camera_3d()
	if cam:
		global_position = cam.global_position

func _rebuild() -> void:
	_rebuild_queued = false
	for child in get_children():
		if child.has_meta("distant_clouds_generated"):
			remove_child(child)
			child.queue_free()
	_instances.clear()

	var rng := RandomNumberGenerator.new()
	rng.seed = random_seed
	var meshes: Array[ArrayMesh] = []
	var transforms: Array = []
	for i in variants:
		meshes.append(CloudRing.make_cloud_mesh(rng))
		transforms.append([])

	for i in cloud_count:
		# Even spacing around the horizon with jitter.
		var az := TAU * (float(i) + rng.randf_range(0.15, 0.85)) / float(max(cloud_count, 1))
		var el := deg_to_rad(rng.randf_range(elevation_min_degrees, elevation_max_degrees))
		var dist := rng.randf_range(distance_min, distance_max)
		var dir := Vector3(cos(el) * sin(az), sin(el), cos(el) * cos(az))
		var s := rng.randf_range(size_min, size_max)
		# Long side roughly across the line of sight, so they look wide.
		var yaw := az + PI * 0.5 + rng.randf_range(-0.4, 0.4)
		var b := Basis(Vector3.UP, yaw).scaled(Vector3(s, s * height_scale, s))
		transforms[i % variants].append(Transform3D(b, dir * dist))

	var mat := CloudRing.layered_material(material)
	for i in variants:
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = meshes[i]
		mm.instance_count = transforms[i].size()
		for k in transforms[i].size():
			mm.set_instance_transform(k, transforms[i][k])
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "DistantClouds%d" % i
		mmi.multimesh = mm
		mmi.material_override = mat
		mmi.set_instance_shader_parameter("opacity", opacity)
		mmi.set_instance_shader_parameter("tint", tint)
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mmi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
		# They're huge and far; never let them get culled by the camera's
		# idea of their bounds while it moves.
		mmi.extra_cull_margin = 200.0
		mmi.set_meta("distant_clouds_generated", true)
		add_child(mmi)
		_instances.append(mmi)
