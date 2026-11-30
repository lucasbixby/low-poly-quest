extends Node3D
class_name CylinderTrack

## Attach this to the root node of your cylinder (an AnimatableBody3D
## with MeshInstance3D + CollisionShape3D children). AnimatableBody3D
## is Godot's body type for collision that moves from code; with
## sync_to_physics off, each roll/shift is visible to raycasts right away.
##
## Godot's cylinder primitives default to having their long axis along
## local Y. For this "rolling log" effect the cylinder should lie on
## its side with its axis along X, so rotate the mesh/collision children
## 90 degrees around Z in the editor before running.
##
## This script only handles rolling and shifting. Standing height is
## figured out by player.gd via a downward raycast against whatever
## collision shapes actually exist; the player also passes in how far
## that ground is from the track's axis, so rolling covers the same
## distance per second as shifting sideways.

## One speed for every direction, in meters per second along the
## ground. Sideways movement shifts the track by exactly this much;
## forward/back rolls it by the angle that moves the surface under
## the player by the same distance (angle = distance / radius), so
## going across the street feels the same as going down it.
@export var move_speed: float = 10.0
@export var sprint_bonus: float = 6.0
@export var shift_limit: float = 25.0

## Fallback radius used until the player reports the real one (the
## road collision cylinder is 40 m).
@export var default_radius: float = 40.0

var _start_x: float = 0.0
var _sprinting: bool = false

func _ready() -> void:
	_start_x = position.x

## Call with true while sprint is held, false otherwise.
func set_sprinting(active: bool) -> void:
	_sprinting = active

## Current ground speed in m/s, including sprint.
func current_speed() -> float:
	return move_speed + (sprint_bonus if _sprinting else 0.0)

## Positive = player moving forward. Rotates the track about its own
## X axis, simulating the player running along the top. surface_radius
## is the distance from the track's axis to the ground the player is
## standing on (road and sidewalk differ slightly), so the ground
## always slides by current_speed() m/s whatever the surface.
func roll(input: float, delta: float, surface_radius: float = -1.0) -> void:
	var r := surface_radius if surface_radius > 0.0 else default_radius
	rotate_x(-input * current_speed() / r * delta)

## Positive = player moving right. Translates the whole track sideways
## under the (world-stationary) player.
func shift(input: float, delta: float) -> void:
	var new_x := position.x - input * current_speed() * delta
	if shift_limit > 0.0:
		new_x = clamp(new_x, _start_x - shift_limit, _start_x + shift_limit)
	position.x = new_x
