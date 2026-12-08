class_name HouseDoors
extends Node

## Lets the chimp walk into the houses on the street.
##
## Walk up to a house's front door (on foot, not on a Vespa) and press
## E (the "interact" action) to go inside that house type's interior (scenes/interiors/
## house_var_N_interior.tscn, N from the Blender name "single house var
## N ..."). Inside, walk back into the door to come out again, standing
## in front of the same door.
##
## The street isn't unloaded while you're inside: it's hidden and
## paused, and the interior is added far below it with its own on-foot
## chimp (the same FreePlayer as the Vespa test scene). Coming back out
## un-hides everything exactly as you left it, parked Vespas included.

signal entered_house(house_var: int)
signal left_house

@export var player: CharacterBody3D
@export var track: CylinderTrack
@export var vespa_spawner: Node
## The imported house rows (children are the individual houses).
@export var house_roots: Array[Node3D] = []
## Nodes hidden while you're inside (the street, the clouds).
@export var hide_while_inside: Array[Node3D] = []
## Interior scene for house var N: the %d is replaced with N.
@export var interior_path_pattern: String = "res://scenes/interiors/house_var_%d_interior.tscn"
## Where the interiors are put, far away from the street's collision.
@export var interior_origin: Vector3 = Vector3(0, -3000, 0)
## How close to the door (in front of it) you have to be to press E (m).
@export var enter_distance: float = 4.0
## Where you stand after coming out, in front of the door (m).
@export var exit_distance: float = 6.0

## One entry per house: the house node, its door mesh, and the door's
## bottom-center / outward normal / sideways axis in the house's own
## space (the house rows roll with the track, so these are turned into
## world space every frame).
var _doors: Array[Dictionary] = []
var _interior: HouseInterior
var _inside_door: Dictionary = {}
## The door you're standing at (empty when you're not at one).
var _near_door: Dictionary = {}
var _hud: CanvasLayer
var _hint: Label
var _hint_timer: float = 0.0
var _interior_scenes: Dictionary = {}

func _ready() -> void:
	if track == null and player:
		track = player.get("cylinder_track")
	for root in house_roots:
		if root == null:
			continue
		for house in root.get_children():
			_add_door(house as Node3D)
	_build_hud()

func is_inside() -> bool:
	return _interior != null

func get_door_count() -> int:
	return _doors.size()

func _add_door(house: Node3D) -> void:
	if house == null:
		return
	var m := RegEx.create_from_string("var (\\d+)").search(String(house.name))
	if m == null:
		return
	var house_var := int(m.get_string(1))
	for child in house.get_children():
		var mi := child as MeshInstance3D
		if mi == null or mi.mesh == null or String(mi.name).begins_with("upper"):
			continue
		var mat := mi.get_active_material(0)
		var tex := ""
		if mat is BaseMaterial3D and mat.albedo_texture:
			tex = mat.albedo_texture.resource_path.get_file().to_lower()
		if not tex.contains("door"):
			continue
		# In the house's own space "up" is -Y and the street side is +Z
		# (that's how the houses come out of Blender's glTF export).
		var box: AABB = mi.transform * mi.get_aabb()
		_doors.append({
			"house": house,
			"var": house_var,
			"mesh": mi,
			"bottom": Vector3(box.get_center().x, box.end.y, box.end.z),
			"half_width": box.size.x * 0.5,
			"uv_rect": _uv_rect(mi.mesh),
		})
		return
	push_warning("HouseDoors: no door found on %s" % house.name)

func _physics_process(_delta: float) -> void:
	_near_door = _find_near_door()

## The door the on-foot chimp is standing in front of, or {} if none
## (or if you're riding a Vespa / already inside).
func _find_near_door() -> Dictionary:
	if _interior or player == null or track == null:
		return {}
	if player.process_mode == Node.PROCESS_MODE_DISABLED:
		return {}   # On a Vespa (VespaSpawner pauses the walking chimp).
	if vespa_spawner and vespa_spawner.has_method("get_current_vespa") and vespa_spawner.get_current_vespa() != null:
		return {}
	var feet := _feet()
	for door in _doors:
		var f := _door_frame(door)
		var d: Vector3 = feet - f.origin
		var out := d.dot(f.normal)
		if absf(d.dot(f.side)) < f.half_width and out > -1.0 and out < enter_distance and absf(d.dot(f.up)) < 5.0:
			return door
	return {}

func is_at_door() -> bool:
	return not _near_door.is_empty()

## World-space door: origin (bottom center), outward normal, sideways
## axis, up, and half width in meters.
func _door_frame(door: Dictionary) -> Dictionary:
	var house: Node3D = door.house
	var xf := house.global_transform
	return {
		"origin": xf * (door.bottom as Vector3),
		"normal": xf.basis.z.normalized(),
		"side": xf.basis.x.normalized(),
		"up": -xf.basis.y.normalized(),
		"half_width": door.half_width * xf.basis.x.length(),
	}

func enter(door: Dictionary) -> void:
	var scene := _interior_scene(door.var)
	if scene == null:
		_show_hint("No inside for this house yet (house var %d)." % door.var)
		return
	_inside_door = door
	_set_street_active(false)
	_interior = scene.instantiate() as HouseInterior
	_interior.position = interior_origin
	var mi: MeshInstance3D = door.mesh
	_interior.set_door_material(mi.get_active_material(0), door.uv_rect)
	get_parent().add_child(_interior)
	_interior.exit_requested.connect(_on_exit_requested, CONNECT_DEFERRED)
	var cam := _interior.get_node_or_null("Player/CameraArm/Camera3D") as Camera3D
	if cam:
		cam.make_current()
	_show_hint("Walk back into the door to go outside")
	entered_house.emit(door.var)

func leave() -> void:
	if _interior == null:
		return
	_interior.queue_free()
	_interior = null
	_set_street_active(true)
	# Slide the street so you stand in front of the door you came in
	# through, facing away from it.
	var f := _door_frame(_inside_door)
	var feet := _feet()
	var target: Vector3 = feet - f.normal * exit_distance
	var offset: Vector3 = f.origin - target
	track.roll_distance(offset.z, _surface_radius())
	track.shift_distance(offset.x)
	var n: Vector3 = f.normal
	player.rotation.y = atan2(-n.x, -n.z)
	var model := player.get_node_or_null("Model")
	if model and model.has_method("snap_facing"):
		model.snap_facing()
	_near_door = {}
	_inside_door = {}
	left_house.emit()

func _on_exit_requested() -> void:
	leave()

func _unhandled_input(event: InputEvent) -> void:
	# E at a door goes inside. This node comes after VespaSpawner in the
	# scene, so it sees the key first and keeps it from also trying to
	# get on a Vespa.
	if event.is_action_pressed("interact") and not _interior:
		_near_door = _find_near_door()
		if not _near_door.is_empty():
			get_viewport().set_input_as_handled()
			enter(_near_door)
			return
	# The street player (which normally toggles the mouse) is paused
	# while you're inside.
	if _interior and event.is_action_pressed("ui_cancel"):
		Input.mouse_mode = (Input.MOUSE_MODE_VISIBLE if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
			else Input.MOUSE_MODE_CAPTURED)

func _process(delta: float) -> void:
	_hint_timer -= delta
	if _hint_timer <= 0.0 and is_at_door():
		_hint.text = "Press E to go inside"
		_hint.visible = true
	else:
		_hint.visible = _hint_timer > 0.0

func _set_street_active(active: bool) -> void:
	for n in hide_while_inside:
		if n:
			n.visible = active
	player.process_mode = Node.PROCESS_MODE_INHERIT if active else Node.PROCESS_MODE_DISABLED
	player.visible = active
	if vespa_spawner:
		vespa_spawner.process_mode = Node.PROCESS_MODE_INHERIT if active else Node.PROCESS_MODE_DISABLED
		for c in vespa_spawner.get_children():
			if c is CanvasLayer:
				c.visible = active
	if active:
		var cam := player.get_node_or_null("CameraArm/Camera3D") as Camera3D
		if cam:
			cam.make_current()

func _interior_scene(house_var: int) -> PackedScene:
	if not _interior_scenes.has(house_var):
		var path := interior_path_pattern % house_var
		_interior_scenes[house_var] = load(path) if ResourceLoader.exists(path) else null
	return _interior_scenes[house_var]

func _feet() -> Vector3:
	return player.global_position + Vector3.DOWN * float(player.get("stand_height_offset"))

func _surface_radius() -> float:
	var feet := _feet()
	var c := track.global_position
	return Vector2(feet.y - c.y, feet.z - c.z).length()

## Bounds of the door mesh's UVs, so the inside door shows the same
## part of the texture as the outside one.
static func _uv_rect(mesh: Mesh) -> Rect2:
	var arrays := mesh.surface_get_arrays(0)
	var uvs = arrays[Mesh.ARRAY_TEX_UV]
	if not uvs is PackedVector2Array or uvs.is_empty():
		return Rect2(0, 0, 1, 1)
	var lo: Vector2 = uvs[0]
	var hi: Vector2 = uvs[0]
	for uv in uvs:
		lo = lo.min(uv)
		hi = hi.max(uv)
	return Rect2(lo, hi - lo)

func _show_hint(text: String) -> void:
	_hint.text = text
	_hint_timer = 3.0

func _build_hud() -> void:
	_hud = CanvasLayer.new()
	add_child(_hud)
	_hint = Label.new()
	_hint.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP)
	_hint.position.y += 40.0
	_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_hint.grow_horizontal = Control.GROW_DIRECTION_BOTH
	_hint.add_theme_font_size_override("font_size", 28)
	_hint.add_theme_color_override("font_outline_color", Color.BLACK)
	_hint.add_theme_constant_override("outline_size", 8)
	_hint.visible = false
	_hud.add_child(_hint)
