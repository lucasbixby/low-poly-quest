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
## 1.8 walking / 6.0 sprinting keeps the 2.5x chimp's feet planted
## without its walk looking frantic; the chimp's animation playback
## follows whatever speed is set here (see chimp_animator.gd).
@export var move_speed: float = 1.8
@export var sprint_bonus: float = 4.2
## How far you can walk sideways from the middle of the road. 30.25
## lets you cross the lawn (LawnLeft/LawnRight in the street scene)
## and stand about 1 to 2 m from the house doors, close enough to go in.
@export var shift_limit: float = 30.25

## Fallback radius used until the player reports the real one (the
## road collision cylinder is 40 m).
@export var default_radius: float = 40.0

## Imported models (the house rows) that should block the camera.
## On start, a collision shape is built from every mesh under each of
## these, on physics layer 2 ("walls"), so a Blender re-export picks up
## new geometry automatically. Layer 2 is separate from the road on
## purpose: the player's ground check only looks at layer 1.
@export var wall_roots: Array[NodePath] = []
@export_flags_3d_physics var wall_collision_layer: int = 2
## Mesh surfaces whose material name is listed here get no collision.
## The grass tufts are skipped (half a million tiny triangles, and the
## camera shouldn't bump into individual blades), but the grass ground
## strips under them still block the camera.
@export var wall_skip_materials: PackedStringArray = ["grass_tuft"]

var _start_x: float = 0.0
var _sprinting: bool = false

func _ready() -> void:
	_start_x = position.x
	_build_wall_collision()

func _build_wall_collision() -> void:
	if wall_roots.is_empty():
		return
	var body := StaticBody3D.new()
	body.name = "WallCollision"
	body.collision_layer = wall_collision_layer
	body.collision_mask = 0
	add_child(body)
	for path in wall_roots:
		var root := get_node_or_null(path) as Node3D
		if root == null:
			push_warning("CylinderTrack: wall root %s not found." % path)
			continue
		for mesh_instance: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
			if mesh_instance.mesh == null:
				continue
			# Bake the mesh's track-local transform (including the 5.7x
			# import scale) into the triangles, since physics shapes don't
			# like scaled CollisionShape3D nodes.
			var xform := global_transform.affine_inverse() * mesh_instance.global_transform
			var faces := _collision_faces(mesh_instance)
			if faces.is_empty():
				continue
			for i in faces.size():
				faces[i] = xform * faces[i]
			var concave := ConcavePolygonShape3D.new()
			concave.set_faces(faces)
			# Blender faces can point either way; collide from both sides.
			concave.backface_collision = true
			var shape := CollisionShape3D.new()
			shape.shape = concave
			body.add_child(shape)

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

## Rolls the track so the ground under the player slides by
## `distance` meters along -Z (as if the player moved +Z by that much).
## Used by vehicles that set their own speed.
func roll_distance(distance: float, surface_radius: float = -1.0) -> void:
	var r := surface_radius if surface_radius > 0.0 else default_radius
	rotate_x(-distance / r)

## Shifts the track as if the player moved `distance` meters along +X.
## Returns how far it actually moved (less at shift_limit).
func shift_distance(distance: float) -> float:
	var old_x := position.x
	var new_x := old_x - distance
	if shift_limit > 0.0:
		new_x = clamp(new_x, _start_x - shift_limit, _start_x + shift_limit)
	position.x = new_x
	return old_x - new_x

## Triangles of every surface of the mesh except those whose material
## is in wall_skip_materials.
func _collision_faces(mesh_instance: MeshInstance3D) -> PackedVector3Array:
	var mesh := mesh_instance.mesh
	var faces := PackedVector3Array()
	for surface in mesh.get_surface_count():
		var material := mesh_instance.get_active_material(surface)
		if material != null and material.resource_name in wall_skip_materials:
			continue
		var arrays := mesh.surface_get_arrays(surface)
		var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var indices = arrays[Mesh.ARRAY_INDEX]
		if indices is PackedInt32Array and not indices.is_empty():
			for index in indices:
				faces.append(verts[index])
		else:
			faces.append_array(verts)
	return faces
