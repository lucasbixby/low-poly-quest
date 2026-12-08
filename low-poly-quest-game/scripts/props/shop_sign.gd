@tool
class_name ShopSign
extends Node3D

## A shop sign that keeps its real size (meters) wherever you drop it.
##
## The houses come out of Blender with big, uneven scales (a house node
## is scaled about 7.6 x 15.8 x 7.6), so a sign put straight under a
## house would be stretched huge. This node undoes whatever scale its
## parents have, so you can drop the sign under a house (or anywhere),
## move/rotate it freely, and it always stays 1:1 with the world.
##
## The sign's origin is the middle of the TOP of the door, on the wall,
## and the sign faces +Z. Under a house node the house's "up" is -Y, so
## turn the sign 180 degrees around Z (rotation 0, 0, 180).
##
## Where it fits on each house type (measured from the door's top
## middle, "up" along the wall and "out" toward the street, in meters):
##   house var 1 (stone, awning over the door): up 4.2, out 0.40
##       (above the awning, under the window)
##   house var 2 (tall stone/grey): up 0, out 0.34 (the wall above the
##       door sticks out 0.34 m past the door itself)
##   house var 3 (wooden, awning over the door): up 2.1, out 0.81
##       (above the awning, between the first-floor windows)

## Extra size multiplier, in case you want one sign bigger/smaller.
@export var size: float = 1.0:
	set(v):
		size = v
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
	model.transform.basis = g.inverse() * g.orthonormalized().scaled(Vector3.ONE * size)
