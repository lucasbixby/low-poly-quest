@tool
class_name TreeProp
extends Node3D

## A low-poly tree that keeps its real size (meters) wherever you drop it.
##
## Made by blender_projects/trees/make_trees.py. The origin is the bottom
## of the trunk, on the ground, and the tree grows along this node's +Y.
## The trunk carries on 0.6 m below the origin, so you can sink the tree
## a little into the curved road or grass without it floating.
##
## Like the shop signs, this node undoes any scale its parents have (the
## house rows are scaled up a lot in the street scene), so the tree stays
## 1:1 with the world under the track, a house row, or anywhere else.
## Use `size` to make one tree bigger or smaller, and `turn` to spin it so
## copies of the same tree don't look identical.
##
## Real sizes at size 1 (width x height): ash ~16 x 21 m, Norfolk pine
## ~15 x 25 m, fir ~9 x 31 m, oak ~25 x 17 m. The chimp is ~3.3 m tall.

## Size multiplier (1 = the size it was modelled at).
@export_range(0.1, 4.0, 0.05) var size: float = 1.0:
	set(v):
		size = v
		_fit()

## Spin around the trunk, in degrees, to vary copies of the same tree.
@export_range(-180.0, 180.0, 1.0) var turn: float = 0.0:
	set(v):
		turn = v
		_fit()

func _ready() -> void:
	if Engine.is_editor_hint():
		set_notify_transform(true)
	_fit()

func _notification(what: int) -> void:
	if what == NOTIFICATION_TRANSFORM_CHANGED:
		_fit()

func _fit() -> void:
	if not is_inside_tree():
		return
	var model := get_node_or_null("Model") as Node3D
	if model == null:
		return
	# Give the model this node's world rotation with no scale or stretch.
	var g := global_transform.basis
	var spin := Basis(Vector3.UP, deg_to_rad(turn))
	model.transform.basis = g.inverse() * g.orthonormalized() * spin.scaled(Vector3.ONE * size)
