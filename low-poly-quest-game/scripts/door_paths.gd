@tool
class_name DoorPaths
extends Node3D

## Little concrete paths across the lawn, from the sidewalk to every
## house's front door.
##
## Put this under CylinderTrack (with no offset of its own) so the paths
## roll with the street. The doors are found the same way HouseDoors
## finds them (the mesh with a "door" texture in each house), so if you
## move a house row the paths follow: they're rebuilt every time the
## scene starts, and in the editor when you press "Rebuild paths".
##
## The path meshes are made in code and never saved into the scene.
## When the game runs, the grass tufts sitting on a path are also
## removed so they don't poke up through the concrete (that part only
## happens in the game, not in the editor, so the editor never saves a
## changed grass mesh).

## The imported house rows (each child is one house).
@export var house_roots: Array[NodePath] = []
## Grass strips whose tufts are cleared off the paths when the game runs.
@export var grass_roots: Array[NodePath] = []

@export_group("Shape")
## How far from the middle of the road a path starts (m). The sidewalk's
## outer edge is at about 25.4 m; starting a bit inside tucks the path
## under it.
@export var start_x: float = 25.2
## Distance from the street's axis to the top of the paths (m). The
## lawn is about 40.6 to 40.8 m out, the sidewalk 40.9 m.
@export var top_radius: float = 40.92
## How deep the slabs go below their top (m).
@export var thickness: float = 0.4
## Extra width on top of the door's own width (m, both sides together).
@export var extra_width: float = 0.4
## Stop this far short of the door's face, so the slab doesn't poke
## into the door (m).
@export var door_gap: float = 0.05
## Length of one paving slab along the path, and the gap between slabs (m).
@export var slab_length: float = 1.8
@export var slab_gap: float = 0.08
## Tint multiplied over the texture (white = the texture as it is).
@export var color: Color = Color(1, 1, 1)
## Surface texture. The street scene uses the sidewalk's own texture.
@export var texture: Texture2D
## How much of the texture one meter covers. 0.49 matches the
## sidewalk slabs in the road model.
@export var uv_per_meter: float = 0.49

@export_tool_button("Rebuild paths") var rebuild_button: Callable = _build

## One rect per path in this node's space: x range, angle and half
## width (m), used to clear grass tufts.
var _footprints: Array[Dictionary] = []
var _mesh_instance: MeshInstance3D
## Texture offset for the path being built, so paths don't all show the
## same patch of the texture.
var _uv_offset := Vector2.ZERO

func _ready() -> void:
	_build()
	if not Engine.is_editor_hint():
		_clear_tufts()

func _build() -> void:
	if not is_inside_tree():
		return
	if _mesh_instance:
		_mesh_instance.queue_free()
	_footprints.clear()
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	st.set_smooth_group(-1)
	var count := 0
	for path in house_roots:
		var root := get_node_or_null(path) as Node3D
		if root == null:
			continue
		for house in root.get_children():
			var door := _find_door(house as Node3D)
			if door.is_empty():
				continue
			_add_path(st, door)
			count += 1
	if count == 0:
		return
	st.generate_normals()
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	mat.albedo_texture = texture
	mat.roughness = 0.9
	st.set_material(mat)
	_mesh_instance = MeshInstance3D.new()
	_mesh_instance.name = "PathMesh"
	_mesh_instance.mesh = st.commit()
	add_child(_mesh_instance)

## The door of a house in this node's space: bottom center, and its
## half width. {} if the house has no door mesh.
func _find_door(house: Node3D) -> Dictionary:
	if house == null:
		return {}
	for child in house.get_children():
		var mi := child as MeshInstance3D
		if mi == null or mi.mesh == null or String(mi.name).begins_with("upper"):
			continue
		var mat := mi.get_active_material(0)
		if not (mat is BaseMaterial3D and mat.albedo_texture):
			continue
		if not mat.albedo_texture.resource_path.get_file().to_lower().contains("door"):
			continue
		# In the house's own space "up" is -Y and the street side is +Z
		# (see HouseDoors).
		var box: AABB = mi.transform * mi.get_aabb()
		var xf := global_transform.affine_inverse() * house.global_transform
		return {
			"bottom": xf * Vector3(box.get_center().x, box.end.y, box.end.z),
			"half_width": box.size.x * 0.5 * xf.basis.x.length(),
		}
	return {}

func _add_path(st: SurfaceTool, door: Dictionary) -> void:
	var bottom: Vector3 = door.bottom
	var side := signf(bottom.x)
	var angle := atan2(bottom.z, bottom.y)
	var half_w: float = door.half_width + extra_width * 0.5
	var x0 := side * start_x
	var x1 := bottom.x - side * door_gap
	_footprints.append({"x_min": minf(x0, x1), "x_max": maxf(x0, x1), "angle": angle, "half_width": half_w})
	_uv_offset = Vector2(fposmod(angle * 7.31, 1.0), fposmod(bottom.x * 0.173 + angle * 3.7, 1.0))
	var length := absf(x1 - x0)
	var slabs := maxi(1, roundi(length / slab_length))
	var step := length / slabs
	for i in slabs:
		var a := x0 + side * (i * step + (slab_gap * 0.5 if i > 0 else 0.0))
		var b := x0 + side * ((i + 1) * step - (slab_gap * 0.5 if i < slabs - 1 else 0.0))
		_add_slab(st, minf(a, b), maxf(a, b), angle, half_w)

## A curved slab: x from xa to xb, centered on `angle`, half_w meters
## to each side along the ground.
func _add_slab(st: SurfaceTool, xa: float, xb: float, angle: float, half_w: float) -> void:
	var r_top := top_radius
	var r_bot := top_radius - thickness
	var half_angle := half_w / r_top
	var segs := maxi(2, ceili(half_angle * 2.0 / deg_to_rad(2.0)))
	var top_a: Array[Vector3] = []
	var top_b: Array[Vector3] = []
	var bot_a: Array[Vector3] = []
	var bot_b: Array[Vector3] = []
	for s in segs + 1:
		var t := angle - half_angle + half_angle * 2.0 * s / segs
		var dir := Vector3(0.0, cos(t), sin(t))
		top_a.append(Vector3(xa, 0, 0) + dir * r_top)
		top_b.append(Vector3(xb, 0, 0) + dir * r_top)
		bot_a.append(Vector3(xa, 0, 0) + dir * r_bot)
		bot_b.append(Vector3(xb, 0, 0) + dir * r_bot)
	for s in segs:
		_quad(st, top_a[s], top_a[s + 1], top_b[s + 1], top_b[s])   # top
		_quad(st, bot_a[s], bot_a[s + 1], top_a[s + 1], top_a[s])   # end at xa
		_quad(st, top_b[s], top_b[s + 1], bot_b[s + 1], bot_b[s])   # end at xb
	_quad(st, bot_a[0], top_a[0], top_b[0], bot_b[0])                 # long sides
	_quad(st, top_a[segs], bot_a[segs], bot_b[segs], top_b[segs])

## Adds a quad, wound so its face points away from the street's axis
## for the top (the other faces are made to match).
func _quad(st: SurfaceTool, a: Vector3, b: Vector3, c: Vector3, d: Vector3) -> void:
	# Texture coordinates in meters along the ground: x, distance around
	# the street, and height. Each face uses the two that change across it.
	var m: Array[Vector3] = []
	for p in [a, b, c, d]:
		m.append(Vector3(p.x, atan2(p.z, p.y) * top_radius, Vector2(p.y, p.z).length()))
	var lo: Vector3 = m[0]
	var hi: Vector3 = m[0]
	for v in m:
		lo = lo.min(v)
		hi = hi.max(v)
	var span := hi - lo
	var flat := 0 if span.x <= span.y and span.x <= span.z else (1 if span.y <= span.z else 2)
	var uvs: Array[Vector2] = []
	for v in m:
		var uv := Vector2(v.y, v.z) if flat == 0 else (Vector2(v.x, v.z) if flat == 1 else Vector2(v.x, v.y))
		uvs.append(uv * uv_per_meter + _uv_offset)
	for i in [0, 2, 1, 0, 3, 2]:
		st.set_uv(uvs[i])
		st.add_vertex([a, b, c, d][i])

## Removes grass tuft triangles that sit on a path, so they don't stick
## up through it. Each grass mesh gets its own trimmed copy; the
## imported mesh (shared with any copies of the grass) isn't changed.
func _clear_tufts() -> void:
	if _footprints.is_empty():
		return
	var margin := 0.3
	var x_lo := INF
	var x_hi := -INF
	for f in _footprints:
		x_lo = minf(x_lo, f.x_min - margin)
		x_hi = maxf(x_hi, f.x_max + margin)
	for path in grass_roots:
		var root := get_node_or_null(path) as Node3D
		if root == null:
			continue
		for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
			if mi.mesh == null:
				continue
			var xf := global_transform.affine_inverse() * mi.global_transform
			var new_mesh := ArrayMesh.new()
			var changed := false
			for s in mi.mesh.get_surface_count():
				var arrays := mi.mesh.surface_get_arrays(s)
				var material := mi.mesh.surface_get_material(s)
				if material != null and material.resource_name == "grass_tuft":
					var trimmed: Variant = _trim(arrays, xf, x_lo, x_hi, margin)
					if trimmed != null:
						arrays[Mesh.ARRAY_INDEX] = trimmed
						changed = true
				new_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
				new_mesh.surface_set_material(s, material)
			if changed:
				mi.mesh = new_mesh

## The surface's index array without the triangles on a path, or null
## if none are.
func _trim(arrays: Array, xf: Transform3D, x_lo: float, x_hi: float, margin: float) -> Variant:
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var indices = arrays[Mesh.ARRAY_INDEX]
	if not indices is PackedInt32Array or indices.is_empty():
		return null
	var kept := PackedInt32Array()
	kept.resize(indices.size())
	var n := 0
	var removed := false
	for i in range(0, indices.size(), 3):
		var p: Vector3 = xf * verts[indices[i]]
		var drop := false
		if p.x > x_lo and p.x < x_hi:
			var angle := atan2(p.z, p.y)
			var r := Vector2(p.y, p.z).length()
			for f in _footprints:
				if p.x < f.x_min - margin or p.x > f.x_max + margin:
					continue
				if absf(angle_difference(angle, f.angle)) * r < f.half_width + margin:
					drop = true
					break
		if drop:
			removed = true
			continue
		kept[n] = indices[i]
		kept[n + 1] = indices[i + 1]
		kept[n + 2] = indices[i + 2]
		n += 3
	if not removed:
		return null
	kept.resize(n)
	return kept
