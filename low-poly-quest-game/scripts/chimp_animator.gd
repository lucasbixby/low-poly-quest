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
## Playback speed of each movement loop at full speed. Raise these if
## the feet look like they're sliding against the street.
@export var walk_anim_speed: float = 1.4
@export var backpedal_anim_speed: float = 1.2
@export var sprint_anim_speed: float = 1.0
## Seconds of standing still before the occasional "adjust" fidget.
@export var adjust_delay_min: float = 6.0
@export var adjust_delay_max: float = 12.0

var _current: StringName = &""
var _idle_timer: float = 0.0
var _adjust_left: float = 0.0
var _yaw: float = 0.0

func _ready() -> void:
	if player == null:
		player = get_parent() as CharacterBody3D
	if animation_player == null:
		animation_player = find_child("AnimationPlayer", true, false) as AnimationPlayer
	# Start facing away from the camera, the way the body looks.
	_yaw = player.global_rotation.y + PI if player else global_rotation.y
	_reset_idle_timer()
	_play(&"idle")

func _process(delta: float) -> void:
	if player == null or animation_player == null:
		return

	var move: Vector3 = player.get_move_velocity()
	move.y = 0.0
	var speed := move.length()
	var moving := speed > idle_threshold
	var sprinting: bool = player.is_sprinting()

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
			anim_speed = sprint_anim_speed
		elif backpedal:
			anim = &"walk_backward"
			anim_speed = backpedal_anim_speed * clampf(speed, 0.4, 1.0)
		else:
			anim = &"walk_forward"
			anim_speed = walk_anim_speed * clampf(speed, 0.4, 1.0)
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

func _turn_toward(target_yaw: float, delta: float) -> void:
	_yaw = lerp_angle(_yaw, target_yaw, 1.0 - exp(-turn_speed * delta))

func _play(anim: StringName) -> void:
	if anim == _current or not animation_player.has_animation(anim):
		return
	_current = anim
	animation_player.play(anim, blend_time)

func _reset_idle_timer() -> void:
	_idle_timer = randf_range(adjust_delay_min, adjust_delay_max)
