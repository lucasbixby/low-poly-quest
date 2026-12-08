class_name PackageCarrier
extends Node3D

## Shows the blue duffle bag on a chimp model (chimp.glb instance).
##
## Add it as a child of the chimp instance, or let chimp_animator.gd /
## vespa.gd create one. Call set_mode():
##   NONE  no bag
##   HAND  hanging from the right hand by its handles (walking, idle)
##   BACK  slung on the back, strap over the right shoulder and under
##         the left arm (sprinting, riding)
##
## HAND: duffle_bag.glb's origin is the grip. Each frame the grip is put
## in the right hand, the bag hangs straight down (turned with the chimp,
## not twisting with the wrist) and swings a little as the hand moves.
## BACK: duffle_bag_worn.glb was modelled around the chimp's rest pose,
## so it rides on the chest bone with the inverse of that bone's rest.
## Both are rebuilt from blender_projects/duffle_bag/make_duffle_bag.py.

enum Mode { NONE, HAND, BACK }

@export var carry_scene: PackedScene = preload("res://assets/items/duffle_bag/duffle_bag.glb")
@export var worn_scene: PackedScene = preload("res://assets/items/duffle_bag/duffle_bag_worn.glb")
@export var hand_bone: StringName = &"hand.R"
@export var back_bone: StringName = &"chest"

@export_group("In the hand")
## Where the grip sits in the hand bone's space (chimp units: the hand
## bone is 0.097 long along +Y, the fingers carry on past it).
@export var grip_offset: Vector3 = Vector3(0.0, 0.085, 0.0)
## Nudges the bag sideways, away from the leg (chimp units, + = outward).
@export var hang_outward: float = 0.035
## How much the bag swings from the hand's movement, and how quickly
## that swing settles.
@export var swing_amount: float = 0.6
@export var swing_stiffness: float = 60.0
@export var swing_damping: float = 7.0
@export var max_swing_deg: float = 35.0

var mode: Mode = Mode.NONE

var _skeleton: Skeleton3D
var _hand_idx: int = -1
var _carry: Node3D
var _back_attach: BoneAttachment3D
var _worn: Node3D
var _last_grip: Vector3
var _last_vel: Vector3
var _swing: Vector2 = Vector2.ZERO        # x: forward/back, y: sideways (radians)
var _swing_vel: Vector2 = Vector2.ZERO
var _fresh: bool = true

func _ready() -> void:
	# Run after the AnimationPlayer has posed the skeleton this frame.
	process_priority = 100
	_skeleton = get_parent().find_child("Skeleton3D", true, false) as Skeleton3D
	if _skeleton == null:
		push_warning("PackageCarrier: no Skeleton3D under %s" % get_parent().name)
		return
	_hand_idx = _skeleton.find_bone(hand_bone)

	_carry = carry_scene.instantiate()
	_carry.name = "DuffleInHand"
	_carry.top_level = true
	add_child(_carry)

	_back_attach = BoneAttachment3D.new()
	_back_attach.name = "DuffleOnBack"
	_back_attach.bone_name = back_bone
	_skeleton.add_child(_back_attach)
	_worn = worn_scene.instantiate()
	var back_idx := _skeleton.find_bone(back_bone)
	_worn.transform = _skeleton.get_bone_global_rest(back_idx).affine_inverse()
	_back_attach.add_child(_worn)
	_apply_visibility()

func set_mode(new_mode: Mode) -> void:
	if new_mode == mode:
		return
	mode = new_mode
	_fresh = true
	_apply_visibility()

func _apply_visibility() -> void:
	if _carry:
		_carry.visible = mode == Mode.HAND
	if _worn:
		_worn.visible = mode == Mode.BACK

func _notification(what: int) -> void:
	# The back bag lives on the skeleton, not under this node: free it with
	# us. (Not on exit_tree: the Vespa gets reparented when you mount it.)
	if what == NOTIFICATION_PREDELETE and is_instance_valid(_back_attach):
		_back_attach.queue_free()

func _process(delta: float) -> void:
	if mode != Mode.HAND or _skeleton == null or _hand_idx < 0 or delta <= 0.0:
		return
	var model := get_parent() as Node3D
	var hand: Transform3D = _skeleton.global_transform * _skeleton.get_bone_global_pose(_hand_idx)
	# Upright, turned with the chimp (its basis carries the model's scale).
	var upright := model.global_basis.orthonormalized()
	var scale_f := model.global_basis.get_scale().x
	var outward := upright * Vector3(-hang_outward * scale_f, 0, 0)  # chimp's right is -X
	var grip := hand * grip_offset + outward

	# A little pendulum: the bag lags behind the hand's acceleration.
	var vel := (grip - _last_grip) / delta
	if _fresh:
		vel = Vector3.ZERO
		_last_vel = Vector3.ZERO
		_swing = Vector2.ZERO
		_swing_vel = Vector2.ZERO
		_fresh = false
	var accel := upright.inverse() * ((vel - _last_vel) / delta) / maxf(scale_f, 0.001)
	_last_grip = grip
	_last_vel = vel
	var target := Vector2(accel.z, -accel.x) * swing_amount * 0.01
	_swing_vel += ((target - _swing) * swing_stiffness - _swing_vel * swing_damping) * delta
	_swing += _swing_vel * delta
	var lim := deg_to_rad(max_swing_deg)
	_swing = _swing.clamp(Vector2(-lim, -lim), Vector2(lim, lim))

	var tilt := Basis.from_euler(Vector3(_swing.x, 0.0, _swing.y))
	# The bag's length runs along the chimp's facing (bag X -> chimp Z).
	var turn := Basis(Vector3.UP, -PI / 2)
	_carry.global_transform = Transform3D(
		model.global_basis * tilt * turn, grip)
