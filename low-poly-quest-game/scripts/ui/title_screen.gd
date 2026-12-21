class_name TitleScreen
extends Node

## Start screen for the street scene.
##
## While the title is up, the chimp rides a Vespa down the middle of the
## street on its own and a low camera in front of it looks up at the chimp. Because the
## street is a rolling cylinder (the bike stays put, the road and houses
## roll under it), this loops forever by itself.
##
## Press Play (or Enter / Space) and the camera swings around in an arc
## from the title shot to the Vespa's normal chase camera behind the
## chimp, then hands you the controls. The bike keeps cruising until you
## touch W/A/S/D, so the start feels seamless.
##
## Put this node LAST in the scene: nodes further down get input first,
## so it can swallow E / V etc. while the title is showing.
## Untick `enabled` to skip straight into the game while testing.

signal play_started
signal game_started

@export var enabled: bool = true
@export var player: CharacterBody3D
@export var vespa_spawner: Node
## Nodes with HUD text to hide while the title is up (their CanvasLayers).
@export var hide_hud_of: Array[Node] = []

@export_group("Title ride")
## How fast the chimp cruises down the street on the title screen (m/s).
## Keep it under the Vespa's overhead_enter_speed (12) so the camera you
## land in after Play is the normal chase camera.
@export var cruise_speed: float = 9.0

@export_group("Title camera")
## Where the title camera sits, relative to the bike (x = to the bike's
## side, y = up from the road, z = along the street; + is ahead of the
## bike). Low and in front makes the chimp loom over the lens.
@export var side_offset: Vector3 = Vector3(2.8, 0.35, 3.8)
## The point on the bike the camera looks at (above its origin).
@export var look_height: float = 2.4
@export var side_fov: float = 62.0
## Slides the picture sideways (Camera3D.h_offset) so the chimp sits to
## the right of the menu instead of under it. Eases to 0 after Play.
@export var frame_shift: float = -1.3
## Slow drift of the camera so the shot feels alive (m and seconds).
@export var drift_amount: float = 0.35
@export var drift_period: float = 14.0

@export_group("Transition")
## Seconds for the camera to swing from the title shot to behind the chimp.
@export var transition_time: float = 2.8

@export_group("Look")
@export var title_text: String = "LOW POLY QUEST"
@export var title_color: Color = Color(1.0, 0.86, 0.35)
@export var button_color: Color = Color(0.86, 0.29, 0.2)

enum State { OFF, TITLE, TRANSITION }

var _state := State.OFF
var _vespa: Vespa
var _camera: Camera3D
var _ui: CanvasLayer
var _ui_root: Control
var _play_button: Button
var _time: float = 0.0
var _t: float = 0.0
var _from: Transform3D
var _from_fov: float = 50.0
var _waiting_for_takeover := false

func _ready() -> void:
	if not enabled:
		return
	if player == null or vespa_spawner == null:
		push_warning("TitleScreen: assign player and vespa_spawner in the inspector.")
		return
	_build_ui()
	_set_huds_visible(false)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	# Spawning needs ground raycasts, so wait for the physics world.
	await get_tree().physics_frame
	_start_title_ride()

func _start_title_ride() -> void:
	_vespa = vespa_spawner.call("spawn_vespa") as Vespa
	if _vespa == null or not vespa_spawner.call("mount_nearest"):
		push_warning("TitleScreen: couldn't put the chimp on a Vespa.")
		_finish()
		return
	_vespa.set_autopilot(cruise_speed, true)

	_camera = Camera3D.new()
	_camera.name = "TitleCamera"
	add_child(_camera)
	_camera.fov = side_fov
	_camera.h_offset = frame_shift
	_camera.global_transform = _side_transform()
	_camera.make_current()
	_state = State.TITLE
	_play_button.grab_focus()

func is_showing() -> bool:
	return _state != State.OFF

func _unhandled_input(event: InputEvent) -> void:
	if _state == State.OFF:
		return
	# Keep game keys (E, V, Escape...) from reaching the rest of the scene.
	if _state == State.TITLE and event.is_action_pressed("ui_accept"):
		play()
	get_viewport().set_input_as_handled()

## Starts the camera swing into the game (what the Play button does).
func play() -> void:
	if _state != State.TITLE:
		return
	_state = State.TRANSITION
	_t = 0.0
	_from = _camera.global_transform
	_from_fov = _camera.fov
	_play_button.disabled = true
	var fade := create_tween()
	fade.tween_property(_ui_root, "modulate:a", 0.0, 0.5)
	play_started.emit()

func _process(delta: float) -> void:
	if _waiting_for_takeover:
		_check_takeover()
	match _state:
		State.TITLE:
			_time += delta
			_camera.global_transform = _side_transform()
		State.TRANSITION:
			_t = minf(_t + delta / maxf(transition_time, 0.01), 1.0)
			_update_transition(smoothstep(0.0, 1.0, _t))
			if _t >= 1.0:
				_finish()

## The title shot: low, in front of the bike, looking at the chimp, drifting a bit.
func _side_transform() -> Transform3D:
	var phase := TAU * _time / maxf(drift_period, 0.1)
	var offset := side_offset + Vector3(0.0, sin(phase * 2.0) * drift_amount * 0.25, sin(phase) * drift_amount)
	var target := _look_point()
	var pos := _vespa.global_position + _bike_basis() * offset
	return Transform3D(Basis.looking_at(target - pos, Vector3.UP), pos)

## Swings the camera from where it was on the title to the chase camera,
## going around the bike in an arc (not a straight line through it) and
## turning smoothly so the chimp stays in frame the whole way.
func _update_transition(e: float) -> void:
	var chase := _vespa.get_chase_camera()
	var to := chase.global_transform
	var pivot := _look_point()
	var a := _from.origin - pivot
	var b := to.origin - pivot
	var yaw := lerp_angle(atan2(a.x, a.z), atan2(b.x, b.z), e)
	var flat := lerpf(Vector2(a.x, a.z).length(), Vector2(b.x, b.z).length(), e)
	var height := lerpf(a.y, b.y, e)
	var pos := pivot + Vector3(sin(yaw) * flat, height, cos(yaw) * flat)
	var rot := _from.basis.get_rotation_quaternion().slerp(to.basis.get_rotation_quaternion(), e)
	_camera.global_transform = Transform3D(Basis(rot), pos)
	_camera.fov = lerpf(_from_fov, chase.fov, e)
	_camera.h_offset = lerpf(frame_shift, 0.0, e)

func _finish() -> void:
	_state = State.OFF
	if _vespa:
		_vespa.get_chase_camera().make_current()
		_waiting_for_takeover = _vespa.is_on_autopilot()
	if _camera:
		_camera.queue_free()
		_camera = null
	if _ui:
		_ui.queue_free()
		_ui = null
	_set_huds_visible(true)
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	game_started.emit()

## The bike cruises on until you touch the driving keys.
func _check_takeover() -> void:
	if not is_instance_valid(_vespa) or not _vespa.is_ridden():
		_waiting_for_takeover = false
		return
	for action in ["forward", "backward", "left", "right"]:
		if Input.is_action_pressed(action):
			_vespa.set_autopilot(-1.0)
			_waiting_for_takeover = false
			return

func _look_point() -> Vector3:
	return _vespa.global_position + Vector3.UP * look_height

func _bike_basis() -> Basis:
	# From the bike's forward axis: global_rotation.y can come back as 0
	# for a 180 degree yaw (Euler angles (PI, 0, PI)).
	var f := _vespa.global_basis.z
	return Basis(Vector3.UP, atan2(f.x, f.z))

func _set_huds_visible(on: bool) -> void:
	for n in hide_hud_of:
		if n == null:
			continue
		for c in n.get_children():
			if c is CanvasLayer:
				c.visible = on

func _build_ui() -> void:
	_ui = CanvasLayer.new()
	_ui.name = "TitleUI"
	_ui.layer = 10
	add_child(_ui)
	_ui_root = Control.new()
	_ui_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_ui_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui.add_child(_ui_root)

	# Soft dark band down the left so the text reads over the street.
	var shade := TextureRect.new()
	var grad := Gradient.new()
	grad.set_color(0, Color(0, 0, 0, 0.55))
	grad.set_color(1, Color(0, 0, 0, 0.0))
	var tex := GradientTexture2D.new()
	tex.gradient = grad
	tex.fill_from = Vector2(0, 0)
	tex.fill_to = Vector2(1, 0)
	shade.texture = tex
	shade.stretch_mode = TextureRect.STRETCH_SCALE
	shade.anchor_bottom = 1.0
	shade.offset_right = 900.0
	shade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui_root.add_child(shade)

	var box := VBoxContainer.new()
	box.anchor_top = 0.5
	box.anchor_bottom = 0.5
	box.offset_left = 120.0
	box.offset_top = -230.0
	box.offset_right = 900.0
	box.offset_bottom = 230.0
	box.add_theme_constant_override("separation", 22)
	_ui_root.add_child(box)

	var title := Label.new()
	title.text = title_text
	title.add_theme_font_size_override("font_size", 104)
	title.add_theme_color_override("font_color", title_color)
	title.add_theme_color_override("font_outline_color", Color(0.12, 0.06, 0.04))
	title.add_theme_constant_override("outline_size", 22)
	title.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.45))
	title.add_theme_constant_override("shadow_offset_x", 6)
	title.add_theme_constant_override("shadow_offset_y", 8)
	box.add_child(title)

	var spacer := Control.new()
	spacer.custom_minimum_size = Vector2(0, 30)
	box.add_child(spacer)

	_play_button = _make_button("Play")
	_play_button.pressed.connect(play)
	box.add_child(_play_button)
	var quit := _make_button("Quit")
	quit.pressed.connect(func(): get_tree().quit())
	box.add_child(quit)

func _make_button(text: String) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(320, 84)
	b.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	b.focus_mode = Control.FOCUS_ALL
	b.add_theme_font_size_override("font_size", 44)
	b.add_theme_color_override("font_color", Color.WHITE)
	b.add_theme_color_override("font_hover_color", Color.WHITE)
	b.add_theme_color_override("font_focus_color", Color.WHITE)
	b.add_theme_color_override("font_outline_color", Color(0.12, 0.06, 0.04))
	b.add_theme_constant_override("outline_size", 10)
	b.add_theme_stylebox_override("normal", _button_style(button_color.darkened(0.15), 0))
	b.add_theme_stylebox_override("hover", _button_style(button_color.lightened(0.1), 6))
	var focus := _button_style(Color.TRANSPARENT, 6)
	focus.draw_center = false
	focus.shadow_size = 0
	b.add_theme_stylebox_override("focus", focus)
	b.add_theme_stylebox_override("pressed", _button_style(button_color.darkened(0.35), 0))
	b.add_theme_stylebox_override("disabled", _button_style(button_color.darkened(0.35), 0))
	return b

func _button_style(color: Color, border: int) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = color
	s.set_corner_radius_all(14)
	s.set_border_width_all(border)
	s.border_color = title_color
	s.shadow_color = Color(0, 0, 0, 0.35)
	s.shadow_size = 6
	s.shadow_offset = Vector2(0, 5)
	return s
