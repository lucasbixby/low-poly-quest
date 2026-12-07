class_name FreePlayer
extends CharacterBody3D

## On-foot chimp for the driving test scene. Unlike scripts/player.gd
## (which stays put while the rolling street moves under it), this one
## really walks around flat ground with move_and_slide(), so it can
## walk up to a Vespa and get on.
##
## It has the same signals and getters as player.gd that
## chimp_animator.gd reads, so the chimp's walk/sprint/jump animations
## work the same way, plus get_ground_speed() for stride pacing.
##
## Origin is 1 m above the feet, like the main player, so the chimp
## Model node sits at y = -1.

signal jumped(input_dir: Vector2)
signal landed

## Same speeds as the street scene (CylinderTrack move_speed and
## move_speed + sprint_bonus), so the feet stay planted.
@export var walk_speed: float = 1.8
@export var sprint_speed: float = 6.0
@export var ground_acceleration: float = 8.0
@export var ground_deceleration: float = 10.0
@export var air_control: float = 0.8

@export var jump_height: float = 2.0
@export var jump_air_time: float = 1.0
@export var fall_gravity_multiplier: float = 1.8
@export var jump_cut_multiplier: float = 2.5
@export var max_fall_speed: float = 30.0

@export var mouse_sensitivity: float = 0.003
@export var min_pitch_deg: float = -80.0
@export var max_pitch_deg: float = 80.0

@export var camera_distance: float = 5.355
@export_flags_3d_physics var camera_collision_mask: int = 1
@export var camera_radius: float = 0.3
@export var camera_min_distance: float = 0.4
@export var camera_return_speed: float = 8.0

@onready var camera_arm: Node3D = $CameraArm
@onready var camera: Camera3D = $CameraArm/Camera3D
@onready var _collision: CollisionShape3D = $CollisionShape3D

var _pitch: float = 0.0
var _gravity: float = 0.0
var _jump_velocity: float = 0.0
var _move_velocity: Vector3 = Vector3.ZERO
var _sprinting: bool = false
var _airborne: bool = false
var _camera_current_distance: float = 0.0
var _riding: bool = false

func _ready() -> void:
	_gravity = 8.0 * jump_height / (jump_air_time * jump_air_time)
	_jump_velocity = 4.0 * jump_height / jump_air_time
	_pitch = camera_arm.rotation.x
	_camera_current_distance = camera_distance
	floor_snap_length = 0.3

func _unhandled_input(event: InputEvent) -> void:
	if _riding:
		return
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		rotate_y(-event.relative.x * mouse_sensitivity)
		_pitch = clampf(_pitch - event.relative.y * mouse_sensitivity,
			deg_to_rad(min_pitch_deg), deg_to_rad(max_pitch_deg))
		camera_arm.rotation.x = _pitch

func _physics_process(delta: float) -> void:
	if _riding:
		return
	var input_vec := Vector2(Input.get_axis("left", "right"), Input.get_axis("backward", "forward"))
	if input_vec.length() > 1.0:
		input_vec = input_vec.normalized()
	var world_dir: Vector3 = global_basis * Vector3(input_vec.x, 0.0, -input_vec.y)

	var on_floor := is_on_floor()
	if on_floor:
		_sprinting = Input.is_action_pressed("sprint") and input_vec.length_squared() > 0.0

	var rate := air_control
	if on_floor:
		rate = ground_acceleration if world_dir.length_squared() > 0.0 else ground_deceleration
	_move_velocity = _move_velocity.move_toward(world_dir, rate * delta)

	var speed := get_ground_speed()
	var vy := velocity.y
	if on_floor:
		if _airborne:
			_airborne = false
			landed.emit()
		vy = 0.0
		if Input.is_action_just_pressed("jump"):
			vy = _jump_velocity
			_airborne = true
			jumped.emit(input_vec)
	else:
		_airborne = true
		var g := _gravity
		if vy < 0.0:
			g *= fall_gravity_multiplier
		elif not Input.is_action_pressed("jump"):
			g *= jump_cut_multiplier
		vy = maxf(vy - g * delta, -max_fall_speed)

	velocity = Vector3(_move_velocity.x * speed, vy, _move_velocity.z * speed)
	move_and_slide()

func _process(delta: float) -> void:
	if not _riding:
		_update_camera_collision(delta)

## Hides the chimp and freezes it while it's on a Vespa (the Vespa
## shows its own seated chimp). Off again puts it back on its feet.
func set_riding(riding: bool) -> void:
	_riding = riding
	visible = not riding
	_collision.disabled = riding
	camera.current = not riding
	_move_velocity = Vector3.ZERO
	velocity = Vector3.ZERO
	_airborne = false
	# The model's animator would otherwise keep running while hidden.
	var model := get_node_or_null("Model")
	if model:
		model.process_mode = Node.PROCESS_MODE_DISABLED if riding else Node.PROCESS_MODE_INHERIT
		if not riding and model.has_method("snap_facing"):
			model.snap_facing()

func is_riding() -> bool:
	return _riding

# --- Read by chimp_animator.gd -------------------------------------

func get_move_velocity() -> Vector3:
	return _move_velocity

func get_ground_speed() -> float:
	return sprint_speed if _sprinting else walk_speed

func is_sprinting() -> bool:
	return _sprinting

func is_airborne() -> bool:
	return _airborne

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
