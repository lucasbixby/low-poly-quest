extends CharacterBody3D

## Character controller for a "rolling log" style level.
##
## Horizontal movement is still an illusion: the player stays pinned
## to its starting world X/Z while CylinderTrack rolls and shifts
## underneath it. Standing height, jumping, and falling are all real,
## but driven by simple direct kinematics (position += velocity * delta)
## rather than move_and_slide() -- there's no collision response we
## actually need yet (no wall obstacles exist), and move_and_slide()'s
## built-in floor snapping/depenetration was causing intermittent
## missed jumps when landing exactly at a surface's height. Every frame
## a ray is cast straight down from above the player to find whatever
## collision surface actually exists there (road, sidewalk, anything
## else), and the player's Y is measured directly against that hit.
## There's no hand-tracked "zone" data to keep in sync with the real
## geometry. If you add real wall obstacles later that need the player
## to physically collide/slide against them, that's the point to bring
## move_and_slide() back for horizontal motion specifically.
##
## Requires these Input Map actions: forward, backward, left, right, jump, sprint

## Emitted the frame a jump starts, with the input direction at takeoff
## relative to where the body (camera) faces: x = strafe (right +),
## y = forward (+) / backward (-). Zero when jumping from standing still.
signal jumped(input_dir: Vector2)
## Emitted the frame the player touches ground again after being airborne.
signal landed

@export var cylinder_track: CylinderTrack
@export var stand_height_offset: float = 1.0

## How high (in meters) a full (held) jump should reach at its peak,
## and how long it would take (seconds) with both gravity multipliers
## below at 1.0. With the default fall multiplier the real air time is
## a bit shorter, since the way down is faster. Gravity and jump
## velocity are both derived from these two numbers.
@export var jump_height: float = 2.0
@export var jump_air_time: float = 1.0

## Jump "feel" tuning. Gravity is a real acceleration: vertical speed
## starts at the jump velocity, slows to zero at the peak, then speeds
## up on the way down. These make that curve snappier than a plain
## parabola (set both multipliers to 1.0 to get the old symmetric jump).
##   fall_gravity_multiplier: extra gravity once you're falling, so you
##     hang less at the peak and drop faster than you rose.
##   jump_cut_multiplier: extra gravity while still rising if jump is
##     released early -- tap for a short hop, hold for the full height.
##   max_fall_speed: terminal velocity (m/s) so long falls don't get
##     uncontrollably fast.
@export var fall_gravity_multiplier: float = 1.8
@export var jump_cut_multiplier: float = 2.5
@export var max_fall_speed: float = 30.0

## Movement momentum. Your movement direction/speed is a velocity that
## eases toward what you're pressing instead of snapping to it. On the
## ground it reacts quickly; in the air you mostly keep what you had at
## takeoff, so a running jump carries you forward instead of dropping
## straight down.
##   ground_acceleration / ground_deceleration: how fast (per second,
##     0..1 of full speed) you speed up / slow down on the ground.
##   air_control: how fast you can change that velocity while airborne.
##     0 = fully committed to the takeoff direction, higher = more steering.
@export var ground_acceleration: float = 8.0
@export var ground_deceleration: float = 10.0
@export var air_control: float = 0.8

## How far above/below the track to search for ground. Should
## comfortably cover the tallest and lowest points your track geometry
## can ever reach (curbs included).
@export var ground_search_up: float = 60.0
@export var ground_search_down: float = 100.0

## How long (seconds) a jump press is remembered if it doesn't land on
## a frame where the ground is confirmed underneath -- prevents a
## press from being silently dropped by a one-frame raycast hiccup.
@export var jump_buffer_time: float = 0.15

## Mouse-look settings.
@export var mouse_sensitivity: float = 0.003
@export var min_pitch_deg: float = -80.0
@export var max_pitch_deg: float = 80.0

## Third-person camera collision. The camera sits camera_distance
## behind a pivot at the player's head (the CameraArm node; pitch is
## applied to it, yaw to the body). Every frame a small bundle of rays
## is cast from the pivot toward the camera; if a wall or the ground is
## in the way, the camera is pulled in in front of it, so it can't
## phase through houses. It snaps in instantly and eases back out.
##   camera_collision_mask: layers that block the camera (1 = road and
##     sidewalks, 2 = house walls).
##   camera_radius: how far the camera keeps from any surface (also
##     the spread of the ray bundle, so thin gaps don't let it through).
##   camera_return_speed: how fast (m/s) it slides back out once clear.
@export var camera_distance: float = 5.355
@export_flags_3d_physics var camera_collision_mask: int = 3
@export var camera_radius: float = 0.3
@export var camera_min_distance: float = 0.4
@export var camera_return_speed: float = 8.0

@onready var camera_arm: Node3D = $CameraArm
@onready var camera: Camera3D = $CameraArm/Camera3D

var _origin_x: float = 0.0
var _origin_z: float = 0.0
var _pitch: float = 0.0

var _gravity: float = 0.0
var _jump_velocity: float = 0.0
var _vertical_speed: float = 0.0
var _is_airborne: bool = false
var _jump_buffer_timer: float = 0.0
var _move_velocity: Vector3 = Vector3.ZERO
var _sprinting: bool = false
## Distance from the track's axis to the ground under the player,
## refreshed every grounded frame and kept while airborne.
var _surface_radius: float = -1.0
var _camera_current_distance: float = 0.0

func _ready() -> void:
	# height = gravity * air_time^2 / 8, velocity = 4 * height / air_time
	_gravity = 8.0 * jump_height / (jump_air_time * jump_air_time)
	_jump_velocity = 4.0 * jump_height / jump_air_time

	_pitch = camera_arm.rotation.x
	_camera_current_distance = camera_distance

	_origin_x = global_position.x
	_origin_z = global_position.z
	if cylinder_track == null:
		push_warning("Player: no CylinderTrack assigned in the inspector.")
	else:
		var ground := _raycast_ground()
		if ground.hit:
			global_position.y = ground.y
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func _unhandled_input(event: InputEvent) -> void:
	# Press Escape to free the mouse (handy while testing in the editor).
	if event.is_action_pressed("ui_cancel"):
		Input.mouse_mode = (
			Input.MOUSE_MODE_VISIBLE if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
			else Input.MOUSE_MODE_CAPTURED
		)

	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		rotate_y(-event.relative.x * mouse_sensitivity)
		_pitch = clamp(_pitch - event.relative.y * mouse_sensitivity,
			deg_to_rad(min_pitch_deg), deg_to_rad(max_pitch_deg))
		camera_arm.rotation.x = _pitch

func _physics_process(delta: float) -> void:
	if cylinder_track == null:
		return

	var forward_input := Input.get_axis("backward", "forward")
	var strafe_input := Input.get_axis("left", "right")

	# Rotate the input by the body's current facing so "forward" always
	# means "wherever you're looking," not a fixed world axis.
	var input_vec := Vector2(strafe_input, forward_input)
	if input_vec.length() > 1.0:
		input_vec = input_vec.normalized()
	var local_dir := Vector3(input_vec.x, 0.0, -input_vec.y)
	var world_dir: Vector3 = global_transform.basis * local_dir

	# Sprint is only decided on the ground; mid-air you keep whatever
	# speed you took off with. Works in any direction you're moving.
	if not _is_airborne:
		_sprinting = Input.is_action_pressed("sprint") and input_vec.length_squared() > 0.0
	cylinder_track.set_sprinting(_sprinting)

	# Ease the movement velocity toward the input direction. In world
	# space, so turning the camera mid-jump doesn't redirect momentum.
	var rate: float
	if _is_airborne:
		rate = air_control
	elif world_dir.length_squared() > 0.0:
		rate = ground_acceleration
	else:
		rate = ground_deceleration
	_move_velocity = _move_velocity.move_toward(world_dir, rate * delta)

	cylinder_track.roll(_move_velocity.z, delta, _surface_radius)
	cylinder_track.shift(_move_velocity.x, delta)

	# Captured here, unconditionally, so a press is never lost just
	# because this exact frame's raycast happened to miss the ground.
	if Input.is_action_just_pressed("jump"):
		_jump_buffer_timer = jump_buffer_time
	elif _jump_buffer_timer > 0.0:
		_jump_buffer_timer -= delta

	var ground := _raycast_ground()
	if ground.hit and not _is_airborne:
		_surface_radius = ground.radius

	if not _is_airborne:
		if ground.hit:
			global_position.y = ground.y
			if _jump_buffer_timer > 0.0:
				_is_airborne = true
				_vertical_speed = _jump_velocity
				_jump_buffer_timer = 0.0
				jumped.emit(input_vec)
		else:
			# Nothing under us -- start falling for real instead of
			# snapping to some fallback height.
			_is_airborne = true
			_vertical_speed = 0.0
	else:
		var gravity := _gravity
		if _vertical_speed < 0.0:
			gravity *= fall_gravity_multiplier
		elif not Input.is_action_pressed("jump"):
			gravity *= jump_cut_multiplier
		_vertical_speed = maxf(_vertical_speed - gravity * delta, -max_fall_speed)
		global_position.y += _vertical_speed * delta

		# Land the moment real Y falls back down to (or past) whatever
		# the ray currently reports as ground.
		if ground.hit and global_position.y <= ground.y:
			global_position.y = ground.y
			_is_airborne = false
			_vertical_speed = 0.0
			landed.emit()

	global_position.x = _origin_x
	global_position.z = _origin_z

func _process(delta: float) -> void:
	_update_camera_collision(delta)

## Current eased movement velocity in world space (length 0..1 of full
## speed). Read by the chimp model to pick and pace its animations.
func get_move_velocity() -> Vector3:
	return _move_velocity

func is_sprinting() -> bool:
	return _sprinting

func is_airborne() -> bool:
	return _is_airborne

## Seconds from takeoff to landing for a full (held) jump on flat
## ground, including the faster fall. Used to pace the jump animation.
func get_full_jump_air_time() -> float:
	var rise := _jump_velocity / _gravity
	var fall := sqrt(2.0 * jump_height / (_gravity * fall_gravity_multiplier))
	return rise + fall

func _update_camera_collision(delta: float) -> void:
	var pivot := camera_arm.global_transform
	var back := pivot.basis.z.normalized()
	var right := pivot.basis.x.normalized()
	var up := pivot.basis.y.normalized()
	var space := get_world_3d().direct_space_state
	var allowed := camera_distance
	# Center ray plus four offset by camera_radius, so the camera acts
	# like a small ball rather than a single point.
	for offset in [Vector3.ZERO, right, -right, up, -up]:
		var start: Vector3 = pivot.origin + offset * camera_radius
		var end: Vector3 = start + back * (camera_distance + camera_radius)
		var query := PhysicsRayQueryParameters3D.create(start, end, camera_collision_mask, [get_rid()])
		query.hit_back_faces = true
		var hit := space.intersect_ray(query)
		if not hit.is_empty():
			allowed = minf(allowed, start.distance_to(hit.position) - camera_radius)
	allowed = clampf(allowed, camera_min_distance, camera_distance)
	if allowed < _camera_current_distance:
		_camera_current_distance = allowed
	else:
		_camera_current_distance = move_toward(_camera_current_distance, allowed, camera_return_speed * delta)
	camera.position = Vector3(0.0, 0.0, _camera_current_distance)

func _raycast_ground() -> Dictionary:
	# Anchored to the track's own (never-moving) Y rather than the
	# player's current Y, so this stays reliable even mid-fall.
	var anchor_y := cylinder_track.global_position.y
	var from := Vector3(_origin_x, anchor_y + ground_search_up, _origin_z)
	var to := Vector3(_origin_x, anchor_y - ground_search_down, _origin_z)
	var query := PhysicsRayQueryParameters3D.create(from, to)
	query.exclude = [get_rid()]
	# Only the walkable track (layer 1). House walls live on layer 2 so
	# the camera bumps into them but you never "stand" on a roof.
	query.collision_mask = 1
	var result := get_world_3d().direct_space_state.intersect_ray(query)
	if result.is_empty():
		return {"hit": false, "y": 0.0, "radius": -1.0}
	var hit: Vector3 = result.position
	var track_pos := cylinder_track.global_position
	var radius := Vector2(hit.y - track_pos.y, hit.z - track_pos.z).length()
	return {"hit": true, "y": hit.y + stand_height_offset, "radius": radius}
