@tool
class_name TreeProp
extends Node3D

## A low-poly tree or bush that keeps its real size (meters) wherever you
## drop it. Used by scenes/props/trees/ and scenes/props/bushes/.
##
## Made by blender_projects/trees/make_trees.py and
## blender_projects/bushes/make_bushes.py. The origin is the bottom of
## the trunk (or the middle of a bush's footprint), on the ground, and it
## grows along this node's +Y. Trunks carry on 0.6 m below the origin and
## bushes 0.3 m, so you can sink them a little into the curved road or
## grass without them floating.
##
## Like the shop signs, this node undoes any scale its parents have (the
## house rows are scaled up a lot in the street scene), so the tree stays
## 1:1 with the world under the track, a house row, or anywhere else.
## Use `size` to make one tree bigger or smaller, and `turn` to spin it so
## copies of the same tree don't look identical.
##
## Real sizes at size 1 (width x height): ash ~16 x 21 m, Norfolk pine
## ~15 x 25 m, fir ~9 x 31 m, oak ~25 x 17 m. Bushes: round ~3 x 2.2 m,
## flowering ~3 x 2.2 m, tall ~2 x 3.6 m, shrub ~2.6 x 1.4 m, hedge
## 5 m long (along X) x 1.4 wide x 1.8 tall. The chimp is ~3.3 m tall.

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
