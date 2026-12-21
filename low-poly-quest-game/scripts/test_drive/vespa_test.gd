extends Node3D

## Driving test scene controller (scenes/test_drive/vespa_test.tscn).
## Temporary testing helpers, not meant for the real game:
##   V      spawn a Vespa in front of you (oldest is removed past max_vespas)
##   B / C  spawn the kid's bicycle (slowest) / the chopper (fastest)
##   E      get on the nearest Vespa / get off
##   Esc    free or recapture the mouse
## On a Vespa: W throttle, S brake / reverse, A/D steer, mouse look.
## Also shows a small speed / RPM readout.

@export var vespa_scene: PackedScene = preload("res://scenes/test_drive/vespa.tscn")
@export var bicycle_scene: PackedScene = preload("res://scenes/test_drive/bicycle.tscn")
@export var chopper_scene: PackedScene = preload("res://scenes/test_drive/chopper.tscn")
@export var player: FreePlayer
## How far in front of the camera a new Vespa appears (m).
@export var spawn_distance: float = 3.0
## How close you need to be to a Vespa to get on (m).
@export var mount_distance: float = 3.5
## Fastest you can be going and still hop off (m/s).
@export var max_dismount_speed: float = 4.0
@export var max_vespas: int = 4
## Falling below this height puts you back near the start.
@export var fall_reset_height: float = -30.0

var _vespas: Array[Vespa] = []
var _current: Vespa
var _hint_timer: float = 0.0

var _help: Label
var _status: Label
var _rpm_bar: ColorRect
var _rpm_back: ColorRect

func _ready() -> void:
	if player == null:
		player = find_child("Player", true, false) as FreePlayer
	_ensure_action(&"interact", KEY_E)
	_ensure_action(&"spawn_vehicle", KEY_V)
	_ensure_action(&"spawn_bicycle", KEY_B)
	_ensure_action(&"spawn_chopper", KEY_C)
	_build_hud()
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("ui_cancel"):
		Input.mouse_mode = (
			Input.MOUSE_MODE_VISIBLE if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
			else Input.MOUSE_MODE_CAPTURED
		)
	elif event.is_action_pressed("spawn_vehicle") and _current == null:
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

## Puts a fresh Vespa on the ground in front of the player, facing the
## way the camera looks.
func spawn_vespa() -> Vespa:
	return spawn_vehicle(vespa_scene)

func spawn_bicycle() -> Vespa:
	return spawn_vehicle(bicycle_scene)

func spawn_chopper() -> Vespa:
	return spawn_vehicle(chopper_scene)

## Same for any ride-on scene (vespa, bicycle, chopper).
func spawn_vehicle(scene: PackedScene) -> Vespa:
	var vespa := scene.instantiate() as Vespa
	var forward := -player.global_basis.z
	forward.y = 0.0
	forward = forward.normalized()
	var pos := player.global_position + forward * spawn_distance
	pos.y = _ground_height(pos)
	add_child(vespa)
	vespa.global_position = pos
	# Side-on to the player so it's easy to walk up and climb on.
	vespa.rotation.y = atan2(forward.x, forward.z) + PI * 0.5
	_vespas.append(vespa)
	while _vespas.size() > max_vespas:
		var old: Vespa = _vespas.pop_front()
		old.queue_free()
	return vespa

func mount_nearest() -> bool:
	var best: Vespa = null
	var best_dist := mount_distance
	for v in _vespas:
		var d := v.global_position.distance_to(player.global_position - Vector3.UP)
		if d < best_dist:
			best = v
			best_dist = d
	if best == null:
		_show_hint("Nothing to ride nearby. Press V, B or C to spawn one.")
		return false
	_current = best
	player.set_riding(true)
	player.global_position = best.global_position + Vector3.UP
	best.mount()
	return true

func dismount() -> bool:
	if _current == null:
		return false
	if absf(_current.get_speed()) > max_dismount_speed or not _current.is_grounded():
		_show_hint("Slow down to get off.")
		return false
	var v := _current
	_current = null
	v.dismount()
	v.stop_engine()
	# Step off on the left side, facing the way the bike faces.
	var side := v.global_basis.x
	side.y = 0.0
	var pos := v.global_position + side.normalized() * 1.8
	pos.y = _ground_height(pos) + 1.05
	player.global_position = pos
	player.rotation = Vector3(0.0, v.rotation.y + PI, 0.0)
	player.set_riding(false)
	return true

func get_current_vespa() -> Vespa:
	return _current

func _physics_process(_delta: float) -> void:
	# Safety net: anything that falls off the world comes back.
	for v in _vespas:
		if v.global_position.y < fall_reset_height:
			v.global_position = Vector3(0.0, 0.5, 10.0)
			v.reset_motion()
	if not player.is_riding() and player.global_position.y < fall_reset_height:
		player.global_position = Vector3(0.0, 1.5, 0.0)
		player.velocity = Vector3.ZERO

func _process(delta: float) -> void:
	_hint_timer -= delta
	if _current:
		var kmh := _current.get_speed() * 3.6
		if _current.pedal_powered:
			_status.text = "%d km/h   pedalling %d rpm" % [roundi(kmh), roundi(_current.get_cadence())]
		else:
			_status.text = "%d km/h   %d rpm   throttle %d%%" % [
				roundi(kmh), roundi(_current.get_rpm()), roundi(_current.get_throttle() * 100.0)]
		_rpm_back.visible = true
		_rpm_bar.size.x = _rpm_back.size.x * _current.get_rpm() / _current.max_rpm
		_rpm_bar.color = Color(0.95, 0.3, 0.2) if _current.get_rpm_fraction() > 0.92 else Color(0.95, 0.75, 0.2)
	else:
		_rpm_back.visible = false
		if _hint_timer <= 0.0:
			var near := false
			for v in _vespas:
				if v.global_position.distance_to(player.global_position - Vector3.UP) < mount_distance:
					near = true
			_status.text = "Press E to ride" if near else ""

func _show_hint(text: String) -> void:
	_status.text = text
	_hint_timer = 2.0

func _ground_height(pos: Vector3) -> float:
	var query := PhysicsRayQueryParameters3D.create(pos + Vector3.UP * 30.0, pos + Vector3.DOWN * 30.0, 1)
	if player:
		query.exclude = [player.get_rid()]
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	return hit.position.y if not hit.is_empty() else pos.y

func _ensure_action(action: StringName, key: Key) -> void:
	if InputMap.has_action(action):
		return
	InputMap.add_action(action)
	var ev := InputEventKey.new()
	ev.physical_keycode = key
	InputMap.action_add_event(action, ev)

func _build_hud() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	_help = Label.new()
	_help.text = "DRIVING TEST\nV  spawn Vespa   B  bicycle   C  chopper\nE  get on / off\nW  throttle   S  brake / reverse   A D  steer   Space  skid brake\nShift  sprint (on foot)   Space  jump (on foot)\nP  get / drop a package (test)\nEsc  free mouse"
	_help.position = Vector2(24, 20)
	_help.add_theme_font_size_override("font_size", 22)
	_help.add_theme_color_override("font_outline_color", Color.BLACK)
	_help.add_theme_constant_override("outline_size", 6)
	layer.add_child(_help)

	_status = Label.new()
	_status.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM)
	_status.position.y -= 110.0
	_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_status.grow_horizontal = Control.GROW_DIRECTION_BOTH
	_status.add_theme_font_size_override("font_size", 34)
	_status.add_theme_color_override("font_outline_color", Color.BLACK)
	_status.add_theme_constant_override("outline_size", 8)
	layer.add_child(_status)

	_rpm_back = ColorRect.new()
	_rpm_back.color = Color(0, 0, 0, 0.5)
	_rpm_back.size = Vector2(520, 22)
	_rpm_back.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	_rpm_back.position = Vector2(-260, -60)
	layer.add_child(_rpm_back)
	_rpm_bar = ColorRect.new()
	_rpm_bar.size = Vector2(0, 22)
	_rpm_back.add_child(_rpm_bar)
