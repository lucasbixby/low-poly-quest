extends Node3D

## Turns and animates the chimp model to match the player's movement.
##
## Sits on the "Model" pivot under the player (CharacterBody3D). The
## player body itself is yawed by the mouse (it carries the camera), so
## this pivot sets its own world-space yaw every frame: the chimp turns
## toward where it's actually moving, and stays put when you only spin
## the camera while standing still.
##
## The chimp .glb faces +Z in Godot (-Y in Blender), so a yaw of
## atan2(dir.x, dir.z) points it along dir.
##
## Animations (from chimp.glb; Godot drops the "_loop" suffix):
##   idle           standing still
##   adjust         played now and then while idle, then back to idle
##   walk_forward   moving (faces the movement direction)
##   walk_backward  backing up (keeps facing the camera direction)
##   sprint         sprinting in any direction (turns to face it)
##   jump_*         one of five jumps, picked from the input direction
##                  at takeoff (see "Jumps" below)
##
## Jumps: the clip is chosen from what you're pressing the moment you
## jump, relative to the camera: nothing -> jump_standing_clip,
## mostly W -> forward, mostly S -> backward, mostly A/D -> left/right.
## Forward jumps face the direction of travel; standing, backward and
## sideways jumps face the camera direction so the clip reads correctly.
## Each clip is paced so its airborne part (between jump_takeoff_frac
## and jump_land_frac of its length) lasts as long as the real jump;
## after touching down the rest of the clip plays as the landing.
##
## Package: while PackageState.has_package is on, a PackageCarrier on the
## chimp shows the duffle bag, in the right hand normally and on the back
## while sprinting (a sprint jump keeps it on the back).

@export var player: CharacterBody3D
@export var animation_player: AnimationPlayer

## How fast the chimp turns to face its movement (higher = snappier).
@export var turn_speed: float = 10.0
## Cross-fade time (seconds) between animations.
@export var blend_time: float = 0.2
## Below this fraction of full speed the chimp counts as standing still.
@export var idle_threshold: float = 0.1
## Holding back (without much sideways) backpedals instead of turning
## around. Moving within this angle (degrees) of straight back counts.
@export var backpedal_angle_deg: float = 60.0
## How fast (m/s) each loop's planted foot slides backward at normal
## playback speed and the model's own (unscaled) size, measured from
## chimp.glb. Playback speed is set to ground speed / this (times the
## model's scale), so the feet stay planted at any move speed. Change
## the speed in CylinderTrack (move_speed, sprint_bonus), not here;
## only re-measure these if the walk or sprint clips change.
@export var walk_stride_speed: float = 0.404
@export var backpedal_stride_speed: float = 0.404
@export var sprint_stride_speed: float = 1.65
## Slowest playback while easing in or out of a move, so the chimp
## doesn't creep in slow motion.
@export var min_move_anim_speed: float = 0.4
## Seconds of standing still before the occasional "adjust" fidget.
@export var adjust_delay_min: float = 6.0
@export var adjust_delay_max: float = 12.0

@export_group("Jumps")
@export var jump_standing_clip: StringName = &"jump_standing"
@export var jump_forward_clip: StringName = &"jump_forward"
@export var jump_backward_clip: StringName = &"jump_backward"
@export var jump_left_clip: StringName = &"jump_left"
@export var jump_right_clip: StringName = &"jump_right"
## Where in each jump clip (0..1 of its length) the feet leave the
## ground and touch down again.
@export_range(0.0, 1.0) var jump_takeoff_frac: float = 0.1522  # frame 7 of 46
@export_range(0.0, 1.0) var jump_land_frac: float = 0.6739  # frame 31 of 46
## Below this input strength a jump counts as a standing jump.
@export var jump_direction_deadzone: float = 0.2
## Cross-fade into the jump clip (short, so takeoff feels immediate).
@export var jump_blend_time: float = 0.08
## After landing, moving again cuts the landing short after this long.
@export var landing_min_time: float = 0.15

var _current: StringName = &""
var _idle_timer: float = 0.0
var _adjust_left: float = 0.0
var _yaw: float = 0.0

var _jump_clip: StringName = &""
var _jump_face_camera: bool = false
var _jump_landed: bool = false
var _jump_land_timer: float = 0.0

var _carrier: PackageCarrier

func _ready() -> void:
	if player == null:
		player = get_parent() as CharacterBody3D
	if animation_player == null:
		animation_player = find_child("AnimationPlayer", true, false) as AnimationPlayer
	# Start facing away from the camera, the way the body looks.
	_yaw = player.global_rotation.y + PI if player else global_rotation.y
	_reset_idle_timer()
	_play(&"idle")
	if player:
		player.jumped.connect(_on_jumped)
		player.landed.connect(_on_landed)
	var chimp := animation_player.get_parent() if animation_player else null
	if chimp:
		for c in chimp.get_children():
			if c is PackageCarrier:
				_carrier = c
		if _carrier == null:
			_carrier = PackageCarrier.new()
			_carrier.name = "PackageCarrier"
			chimp.add_child.call_deferred(_carrier)

func _process(delta: float) -> void:
	if player == null or animation_player == null:
		return

	var move: Vector3 = player.get_move_velocity()
	move.y = 0.0
	var speed := move.length()
	var moving := speed > idle_threshold
	var sprinting: bool = player.is_sprinting()
	_update_package(sprinting)

	if _jump_clip != &"":
		_process_jump(delta, move, speed, moving)
		return

	# Decide facing and which loop to play.
	var anim: StringName = &"idle"
	var anim_speed := 1.0
	if moving:
		var local: Vector3 = player.global_basis.inverse() * move
		var back_cos := cos(deg_to_rad(backpedal_angle_deg))
		var backpedal := not sprinting and local.z / speed > back_cos
		var facing := -move if backpedal else move
		_turn_toward(atan2(facing.x, facing.z), delta)
		if sprinting:
			anim = &"sprint"
			anim_speed = _stride_playback(speed, sprint_stride_speed)
		elif backpedal:
			anim = &"walk_backward"
			anim_speed = _stride_playback(speed, backpedal_stride_speed)
		else:
			anim = &"walk_forward"
			anim_speed = _stride_playback(speed, walk_stride_speed)
		_reset_idle_timer()
		_adjust_left = 0.0
	else:
		# Standing still: occasionally fidget with the adjust loop.
		if _adjust_left > 0.0:
			_adjust_left -= delta
			anim = &"adjust"
		else:
			_idle_timer -= delta
			if _idle_timer <= 0.0 and animation_player.has_animation(&"adjust"):
				_adjust_left = animation_player.get_animation(&"adjust").length
				_reset_idle_timer()
				anim = &"adjust"

	_play(anim)
	animation_player.speed_scale = anim_speed
	global_rotation.y = _yaw

func _update_package(sprinting: bool) -> void:
	if _carrier == null:
		return
	var mode := PackageCarrier.Mode.NONE
	if PackageState.has_package:
		mode = PackageCarrier.Mode.BACK if sprinting else PackageCarrier.Mode.HAND
	_carrier.set_mode(mode)

## Instantly face away from the camera (e.g. after being teleported).
func snap_facing() -> void:
	if player:
		_yaw = player.global_rotation.y + PI
		global_rotation.y = _yaw

func _on_jumped(input_dir: Vector2) -> void:
	var clip := jump_standing_clip
	if input_dir.length() >= jump_direction_deadzone:
		if absf(input_dir.y) >= absf(input_dir.x):
			clip = jump_forward_clip if input_dir.y > 0.0 else jump_backward_clip
		else:
			clip = jump_right_clip if input_dir.x > 0.0 else jump_left_clip
	if not animation_player.has_animation(clip):
		return  # Clip not exported yet: keep the current animation.
	_jump_clip = clip
	_jump_face_camera = clip != jump_forward_clip
	_jump_landed = false
	_jump_land_timer = 0.0
	_current = clip
	var length := animation_player.get_animation(clip).length
	var air_part := maxf((jump_land_frac - jump_takeoff_frac) * length, 0.01)
	animation_player.play(clip, jump_blend_time)
	animation_player.seek(jump_takeoff_frac * length, true)
	animation_player.speed_scale = air_part / maxf(player.get_full_jump_air_time(), 0.05)

func _on_landed() -> void:
	if _jump_clip == &"":
		return
	_jump_landed = true
	_jump_land_timer = 0.0
	# Landed early (short hop) or late (fell further): jump straight to
	# the touchdown pose and play the landing at normal speed.
	var land_time := jump_land_frac * animation_player.get_animation(_jump_clip).length
	if absf(animation_player.current_animation_position - land_time) > 0.05:
		animation_player.seek(land_time, true)
	animation_player.speed_scale = 1.0

func _process_jump(delta: float, move: Vector3, speed: float, moving: bool) -> void:
	# Facing: forward jumps follow the momentum, the rest face the camera.
	if _jump_face_camera:
		_turn_toward(player.global_rotation.y + PI, delta)
	elif speed > idle_threshold:
		_turn_toward(atan2(move.x, move.z), delta)
	global_rotation.y = _yaw

	var length := animation_player.get_animation(_jump_clip).length
	var land_time := jump_land_frac * length
	if not _jump_landed:
		# Still in the air past the touchdown pose (long fall): hold it.
		if animation_player.current_animation_position >= land_time - 0.02:
			animation_player.speed_scale = 0.0
		return

	_jump_land_timer += delta
	var finished := not animation_player.is_playing() \
		or animation_player.current_animation != _jump_clip \
		or animation_player.current_animation_position >= length - 0.01
	if finished or (moving and _jump_land_timer >= landing_min_time):
		_jump_clip = &""
		_current = &""  # let the normal logic pick and blend the next loop
		_reset_idle_timer()

## Playback speed that makes the planted foot move at the ground speed.
## move_fraction is the player's eased velocity (0..1 of full speed).
func _stride_playback(move_fraction: float, stride_speed: float) -> float:
	var ground_speed := move_fraction * 10.0
	if player.has_method("get_ground_speed"):
		# Free-roaming player (driving test scene).
		ground_speed = move_fraction * player.get_ground_speed()
	elif player.cylinder_track:
		ground_speed = move_fraction * player.cylinder_track.current_speed()
	var model_scale := 1.0
	var model := animation_player.get_parent() as Node3D
	if model:
		model_scale = model.global_basis.get_scale().y
	var playback := ground_speed / maxf(stride_speed * model_scale, 0.001)
	return maxf(playback, min_move_anim_speed)

func _turn_toward(target_yaw: float, delta: float) -> void:
	_yaw = lerp_angle(_yaw, target_yaw, 1.0 - exp(-turn_speed * delta))

func _play(anim: StringName) -> void:
	if anim == _current or not animation_player.has_animation(anim):
		return
	_current = anim
	animation_player.play(anim, blend_time)

func _reset_idle_timer() -> void:
	_idle_timer = randf_range(adjust_delay_min, adjust_delay_max)
