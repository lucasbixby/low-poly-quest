extends Node

## Temporary test helper for the street scene: spawn a Vespa (or the
## kid's bicycle or the chopper) and ride it on the rolling street.
##   V   spawn a Vespa in front of you (oldest is removed past max_vespas)
##   B   spawn the bicycle (slowest), C the chopper (fastest)
##   E   get on the nearest Vespa / get off (only when slow)
## On the Vespa: W throttle, S brake / reverse, A/D steer, hold Space to
## skid to a stop, mouse look.
##
## The street works differently from the test scene: the player never
## moves, the CylinderTrack rolls and shifts under it. So:
##   - A parked Vespa is a child of the track, so it rolls away with
##     the street when you walk off, like the houses do.
##   - Getting on slides the street so the bike is under you, then the
##     bike stays at the player's spot and rolls/shifts the track with
##     its own speed (Vespa.track).
##   - Getting off parks the bike back on the track, one step to your
##     right, and gives you back the chimp.

@export var player: CharacterBody3D
@export var track: CylinderTrack
@export var vespa_scene: PackedScene = preload("res://scenes/test_drive/vespa.tscn")
@export var bicycle_scene: PackedScene = preload("res://scenes/test_drive/bicycle.tscn")
@export var chopper_scene: PackedScene = preload("res://scenes/test_drive/chopper.tscn")
## How far in front of you a new Vespa appears (m).
@export var spawn_distance: float = 3.0
## How close you need to be to a Vespa to get on (m).
@export var mount_distance: float = 3.5
## Fastest you can be going and still hop off (m/s).
@export var max_dismount_speed: float = 4.0
## Where you stand after getting off, sideways from the bike (m).
@export var dismount_offset: float = 1.8
@export var max_vespas: int = 3

var _vespas: Array[Vespa] = []
var _current: Vespa
var _status: Label
var _hint_timer: float = 0.0

func _ready() -> void:
	if track == null and player:
		track = player.get("cylinder_track")
	_build_hud()

func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("spawn_vehicle") and _current == null:
		spawn_vespa()
	elif event.is_action_pressed("spawn_bicycle") and _current == null:
		spawn_bicycle()
	elif event.is_action_pressed("spawn_chopper") and _current == null:
		spawn_chopper()
	elif event.is_action_pressed("interact"):
		if _current:
			dismount()
		else:
			mount_nearest()

func spawn_vespa() -> Vespa:
	return spawn_vehicle(vespa_scene)

func spawn_bicycle() -> Vespa:
	return spawn_vehicle(bicycle_scene)

func spawn_chopper() -> Vespa:
	return spawn_vehicle(chopper_scene)

## Spawns any of the ride-on scenes (they all use vespa.gd).
func spawn_vehicle(scene: PackedScene) -> Vespa:
	var forward := _flat(-player.global_basis.z)
	var pos := _feet() + forward * spawn_distance
	var vespa := scene.instantiate() as Vespa
	vespa.track = track
	track.add_child(vespa)
	var ground := _ground_at(pos)
	if not is_nan(ground):
		pos.y = ground
	# Pointing the way you look, so W rides straight on after getting on.
	var yaw := atan2(forward.x, forward.z)
	vespa.global_transform = Transform3D(Basis(Vector3.UP, yaw), pos)
	vespa.set_parked(true)
	_vespas.append(vespa)
	while _vespas.size() > max_vespas:
		var old: Vespa = _vespas.pop_front()
		old.queue_free()
	return vespa

func mount_nearest() -> bool:
	var feet := _feet()
	var best: Vespa = null
	var best_dist := mount_distance
	for v in _vespas:
		var d := v.global_position.distance_to(feet)
		if d < best_dist:
			best = v
			best_dist = d
	if best == null:
		_show_hint("Nothing to ride nearby. Press V (Vespa), B (bike) or C (chopper).")
		return false

	var radius := _surface_radius()
	# Keep the bike's heading, flattened to world yaw.
	var fwd := _flat(best.global_basis.z)
	# Slide the street so the bike ends up right under the player.
	var offset := best.global_position - feet
	track.roll_distance(offset.z, radius)
	track.shift_distance(offset.x)

	_current = best
	best.reparent(get_parent(), false)
	var pos := feet
	var ground := _ground_at(pos)
	if not is_nan(ground):
		pos.y = ground
	best.global_transform = Transform3D(Basis(Vector3.UP, atan2(fwd.x, fwd.z)), pos)
	best.set_parked(false)
	_set_player_riding(true)
	best.mount()
	return true

func dismount() -> bool:
	if _current == null:
		return false
	if absf(_current.get_speed()) > max_dismount_speed:
		_show_hint("Slow down to get off.")
		return false
	var v := _current
	_current = null
	v.dismount()
	v.stop_engine()
	var yaw := v.rotation.y
	# Park it on the track where it is, then slide the street so the
	# bike sits one step to the player's right (you step off its left).
	v.reparent(track, true)
	v.set_parked(true)
	var left := _flat(v.global_basis.x)
	var radius := _surface_radius()
	track.roll_distance(left.z * dismount_offset, radius)
	track.shift_distance(left.x * dismount_offset)
	player.rotation.y = yaw + PI
	_set_player_riding(false)
	return true

func get_current_vespa() -> Vespa:
	return _current

func _process(delta: float) -> void:
	_hint_timer -= delta
	if _current:
		if _current.pedal_powered:
			_status.text = "%d km/h   pedalling %d rpm" % [roundi(_current.get_speed() * 3.6), roundi(_current.get_cadence())]
		else:
			_status.text = "%d km/h   %d rpm" % [roundi(_current.get_speed() * 3.6), roundi(_current.get_rpm())]
	elif _hint_timer <= 0.0:
		var near := false
		for v in _vespas:
			if v.global_position.distance_to(_feet()) < mount_distance:
				near = true
		_status.text = "Press E to ride" if near else "V: Vespa   B: bike   C: chopper"

func _set_player_riding(riding: bool) -> void:
	player.process_mode = Node.PROCESS_MODE_DISABLED if riding else Node.PROCESS_MODE_INHERIT
	var model := player.get_node_or_null("Model")
	if model:
		model.visible = not riding
		if not riding and model.has_method("snap_facing"):
			model.snap_facing()
	var cam := player.get_node_or_null("CameraArm/Camera3D") as Camera3D
	if cam and not riding:
		cam.current = true

## The player's origin is 1 m above its feet (player.gd stand_height_offset).
func _feet() -> Vector3:
	return player.global_position + Vector3.DOWN * float(player.get("stand_height_offset"))

func _surface_radius() -> float:
	var feet := _feet()
	var ground := _ground_at(feet)
	if is_nan(ground):
		return -1.0
	var c := track.global_position
	return Vector2(ground - c.y, feet.z - c.z).length()

func _ground_at(pos: Vector3) -> float:
	var query := PhysicsRayQueryParameters3D.create(pos + Vector3.UP * 5.0, pos + Vector3.DOWN * 10.0, 1)
	query.exclude = [player.get_rid()]
	var hit := player.get_world_3d().direct_space_state.intersect_ray(query)
	return NAN if hit.is_empty() else hit.position.y

func _flat(v: Vector3) -> Vector3:
	v.y = 0.0
	return v.normalized()

func _show_hint(text: String) -> void:
	_status.text = text
	_hint_timer = 2.0

func _build_hud() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	_status = Label.new()
	_status.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM)
	_status.position.y -= 80.0
	_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_status.grow_horizontal = Control.GROW_DIRECTION_BOTH
	_status.add_theme_font_size_override("font_size", 28)
	_status.add_theme_color_override("font_outline_color", Color.BLACK)
	_status.add_theme_constant_override("outline_size", 8)
	layer.add_child(_status)
