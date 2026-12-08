@tool
class_name HouseOpening
extends Resource

## One window (or the front door) of a house, measured on the OUTSIDE
## of the house in the street, in meters. HouseInterior scales these up
## to place the matching opening on the inside walls.

enum Wall { FRONT, BACK, LEFT, RIGHT }

## Which wall it's on. FRONT is the street side (where the door is).
@export var wall: Wall = Wall.FRONT:
	set(v):
		wall = v
		emit_changed()
## Center of the opening along the wall, from the middle of the wall.
## FRONT/BACK: + is toward the house's RIGHT wall. LEFT/RIGHT: + is
## toward the FRONT wall.
@export var along: float = 0.0:
	set(v):
		along = v
		emit_changed()
## Height of the bottom edge above the ground.
@export var bottom: float = 0.0:
	set(v):
		bottom = v
		emit_changed()
## Width and height.
@export var size: Vector2 = Vector2(4.0, 4.0):
	set(v):
		size = v
		emit_changed()
