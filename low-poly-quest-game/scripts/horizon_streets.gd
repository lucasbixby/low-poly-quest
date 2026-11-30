extends Node3D
class_name HorizonStreets

## Makes the street look like it keeps going past the horizon.
##
## The real street is a ring around the CylinderTrack, so from the
## camera it curves away and drops out of sight a short way ahead and
## behind. This node builds two far streets: one starting just under
## the cylinder past the front horizon and running off into the
## distance, one doing the same behind you. Each is made from the
## game's own assets:
##   - the road, sidewalks and grass ground are the cylinder's own
##     meshes "unrolled" flat, so the texture matches exactly;
##   - the houses are random picks from the house models on the track,
##     placed next to each other on both sides.
## Both use forced perspective: full size where they start, shrinking
## (road width, houses and spacing) further out, and bending gently down.
##
## Everything slides toward you at your walking speed as you walk
## forward (and away when you walk back), growing and spreading outward
## as it nears, until it passes behind the cylinder's own houses and
## sinks into the cylinder where it starts. Walking backward does the
## opposite, and the same houses come back: the layout is fixed by
## random_seed, not rerolled.
##
## Nothing here has collision, and the real cylinder is untouched.

@export var cylinder_track: CylinderTrack
## Nodes on the track whose direct children are single houses.
@export var house_roots: Array[NodePath] = [
	^"../CylinderTrack/left_side_houses",
	^"../CylinderTrack/right_side_houses",
]
## Meshes on the track to unroll into the far road (road, sidewalks,
## grass ground). Surfaces using a material in skip_materials are left
## out (the grass tufts would be half a million triangles).
@export var ground_roots: Array[NodePath] = [
	^"../CylinderTrack/CollisionShape3D/videogame_cylinder_road",
	^"../CylinderTrack/grass_strips",
]
@export var skip_materials: PackedStringArray = ["grass_tuft"]

## Radius of the road surface; also used to turn rolled angle into
## walked distance.
@export var road_radius: float = 40.0
## Where each far street starts: this many degrees around the
## cylinder from the top (ahead and behind), start_sink metres under
## its surface. Starting inside the cylinder means the cut end of the
## street can never be seen, from any camera angle: the cylinder is
## always in front of it.
@export_range(20.0, 80.0) var junction_angle_deg: float = 45.0
@export var start_sink: float = 8.0
## Pushes both far streets this many times further away from the
## camera, scaled up by the same amount, every frame. From the camera
## they look exactly the same (everything stays on the same line of
## sight), but they are physically out past the cylinder's own houses,
## so the houses coming toward you can never cut through the houses
## rolling over the horizon. 1 = off.
@export_range(1.0, 10.0) var depth_scale: float = 3.0
## Forced perspective. Where a far street starts it is full size, the
## same width as the real street, with its houses lined up behind the
## cylinder's houses. Further out everything is shrunk: road width,
## houses, and the distance between them, so the far end is a small
## detail and houses coming toward you grow and slide diagonally
## outward, behind the rolling houses.
##   perspective_distance: how quickly things shrink. At this distance
##     (as walked) along the street everything is half size, at twice
##     it a third, and so on. Smaller = shrinks faster.
##   bend_radius: the street also curves down gently as it goes away,
##     so it stays low instead of climbing to the horizon.
@export var perspective_distance: float = 120.0
@export var bend_radius: float = 500.0
## How far each street's road goes, and how far out houses appear.
@export var road_length: float = 600.0
@export var house_distance: float = 500.0
## Houses rise out of the ground over this distance at the far end,
## and sink over sink_distance past the junction.
@export var rise_distance: float = 60.0
@export var sink_distance: float = 30.0
@export var house_gap: float = 0.5
@export var random_seed: int = 1234

## Unrolled ground is cut into this many pieces around the circle.
const GROUND_CHUNKS := 48

var _house_templates: Array = []  # [{ "node": Node3D, "length": float, "height": float, "side": int, "z_center": float }]
var _ground_chunks: Array[Mesh] = []
var _chunk_angle: float = TAU / GROUND_CHUNKS
var _streets: Array = []  # front and back
var _sequences: Array = [{}, {}]  # per side: virtual slot index -> {template, start}
var _seq_bounds: Array = [[0, -1], [0, -1]]

func _ready() -> void:
	if cylinder_track == null:
		cylinder_track = get_node_or_null(^"../CylinderTrack") as CylinderTrack
	if cylinder_track == null:
		push_warning("HorizonStreets: no CylinderTrack assigned.")
		set_process(false)
		return
	# Wait one frame so every imported model is in place.
	await get_tree().process_frame
	_collect_house_templates()
	_build_ground_chunks()
	for direction in [-1, 1]:  # -1 = in front of the camera (-Z), +1 = behind
		var street := Node3D.new()
		street.name = "FrontStreet" if direction < 0 else "BackStreet"
		add_child(street)
		_streets.append({
			"direction": direction,
			"root": street,
			"ground": [],
			"houses": {},  # "side:slot" -> Node3D
		})
	_update_streets()

func _process(_delta: float) -> void:
	if _streets.is_empty():
		return
	_update_streets()
	_push_back_from_camera()

## Scale this whole node by depth_scale around the camera, so every far
## piece slides straight away from the camera along its own line of sight.
func _push_back_from_camera() -> void:
	var camera := get_viewport().get_camera_3d()
	if camera == null or depth_scale <= 1.0:
		transform = Transform3D.IDENTITY
		return
	var eye := camera.global_position
	if get_parent() is Node3D:
		eye = (get_parent() as Node3D).global_transform.affine_inverse() * eye
	transform = Transform3D(Basis.from_scale(Vector3.ONE * depth_scale), eye - eye * depth_scale)

# --- setup -----------------------------------------------------------

func _track_local(node: Node3D) -> Transform3D:
	return cylinder_track.global_transform.affine_inverse() * node.global_transform

## Angle of a track-local point around the cylinder, measured from the
## top toward -Z (the direction "ahead").
static func _angle_of(p: Vector3) -> float:
	return atan2(-p.z, p.y)

func _collect_house_templates() -> void:
	for side in house_roots.size():
		var root := get_node_or_null(house_roots[side])
		if root == null:
			push_warning("HorizonStreets: house root %s not found." % house_roots[side])
			continue
		for house in root.get_children():
			if not house is Node3D:
				continue
			var local := _track_local(house)
			var bounds := _bounds(house, local)
			# Rotate the house around the cylinder axis so it stands on top.
			var upright := Transform3D(Basis(Vector3.RIGHT, _angle_of(bounds.get_center())), Vector3.ZERO) * local
			bounds = _bounds(house, upright)
			var copy := house.duplicate() as Node3D
			copy.transform = upright
			var holder := Node3D.new()
			holder.add_child(copy)
			_house_templates.append({
				"node": holder,
				"length": bounds.size.z,
				"z_center": bounds.get_center().z,
				"bottom": bounds.position.y,
				"height": bounds.end.y - road_radius,
				"side": side,
			})

## Bounding box of every mesh under node, in a frame where node sits at
## node_xform.
func _bounds(node: Node3D, node_xform: Transform3D) -> AABB:
	var result := AABB()
	var first := true
	var to_node := node.global_transform.affine_inverse()
	for mesh_instance in [node] + node.find_children("*", "MeshInstance3D", true, false):
		if not mesh_instance is MeshInstance3D:
			continue
		var xform: Transform3D = node_xform * to_node * mesh_instance.global_transform
		var box: AABB = mesh_instance.get_aabb()
		for i in 8:
			var p := xform * box.get_endpoint(i)
			if first:
				result = AABB(p, Vector3.ZERO)
				first = false
			else:
				result = result.expand(p)
	return result

## Unrolls the cylinder's ground meshes into GROUND_CHUNKS flat pieces.
## Chunk j holds the triangles between angle j*a and (j+1)*a, laid out
## along -Z from its own origin, so chunks placed end to end rebuild the
## whole ring as one straight road.
func _build_ground_chunks() -> void:
	var tools: Array = []
	for j in GROUND_CHUNKS:
		tools.append({})  # material -> SurfaceTool
	for path in ground_roots:
		var root := get_node_or_null(path) as Node3D
		if root == null:
			push_warning("HorizonStreets: ground root %s not found." % path)
			continue
		for node in [root] + root.find_children("*", "MeshInstance3D", true, false):
			var mesh_instance := node as MeshInstance3D
			if mesh_instance == null or mesh_instance.mesh == null or not mesh_instance.is_visible_in_tree():
				continue
			var xform := _track_local(mesh_instance)
			for surface in mesh_instance.mesh.get_surface_count():
				var material := mesh_instance.get_active_material(surface)
				if material != null and material.resource_name in skip_materials:
					continue
				_unroll_surface(mesh_instance.mesh, surface, xform, material, tools)
	for j in GROUND_CHUNKS:
		var mesh := ArrayMesh.new()
		for material in tools[j]:
			var st: SurfaceTool = tools[j][material]
			st.generate_normals()
			st.commit(mesh)
		_ground_chunks.append(mesh)

func _unroll_surface(mesh: Mesh, surface: int, xform: Transform3D, material: Material, tools: Array) -> void:
	var arrays := mesh.surface_get_arrays(surface)
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var uvs = arrays[Mesh.ARRAY_TEX_UV]
	var colors = arrays[Mesh.ARRAY_COLOR]
	var indices = arrays[Mesh.ARRAY_INDEX]
	var count: int = indices.size() if indices != null and indices.size() > 0 else verts.size()
	for t in range(0, count, 3):
		var ids := [t, t + 1, t + 2]
		if indices != null and indices.size() > 0:
			ids = [indices[t], indices[t + 1], indices[t + 2]]
		var pts := []
		var skip := false
		for id in ids:
			var p: Vector3 = xform * verts[id]
			if Vector2(p.y, p.z).length() < road_radius * 0.75:
				skip = true  # end caps / inner faces
				break
			pts.append(p)
		if skip:
			continue
		var centroid: Vector3 = (pts[0] + pts[1] + pts[2]) / 3.0
		var center_angle := fposmod(_angle_of(centroid), TAU)
		var chunk := int(center_angle / _chunk_angle) % GROUND_CHUNKS
		var key = material if material != null else "none"
		var st: SurfaceTool = tools[chunk].get(key)
		if st == null:
			st = SurfaceTool.new()
			st.begin(Mesh.PRIMITIVE_TRIANGLES)
			if material != null:
				st.set_material(material)
			tools[chunk][key] = st
		for k in 3:
			var p: Vector3 = pts[k]
			# Unwrap next to the triangle's own centre so triangles that
			# straddle the 0/360 seam don't stretch across the circle.
			var a := center_angle + wrapf(_angle_of(p) - center_angle, -PI, PI)
			var radius := Vector2(p.y, p.z).length()
			if uvs != null and uvs.size() > 0:
				st.set_uv(uvs[ids[k]])
			if colors != null and colors.size() > 0:
				st.set_color(colors[ids[k]])
			st.add_vertex(Vector3(p.x, radius, -road_radius * (a - chunk * _chunk_angle)))

# --- per frame -------------------------------------------------------

func _update_streets() -> void:
	var junction := deg_to_rad(junction_angle_deg)
	var rolled := cylinder_track.rolled_angle
	var chunk_length := road_radius * _chunk_angle
	for street in _streets:
		var dir: int = street.direction
		var root: Node3D = street.root
		# Street origin = the cylinder's axis; pieces are placed relative
		# to the start point under the cylinder surface (see _start).
		root.position = cylinder_track.position
		# Angle on the (unrolled) cylinder that sits at the junction.
		var junction_track_angle := rolled + (junction if dir < 0 else -junction)
		_place_ground(street, junction_track_angle, chunk_length)
		_place_houses(street, junction_track_angle)

## Ground chunk j sits at z = R*(junction_angle - j*a), which is exactly
## where that stretch of road would be if the cylinder were flattened
## from the junction outward.
func _place_ground(street: Dictionary, junction_track_angle: float, chunk_length: float) -> void:
	var dir: int = street.direction
	var u := junction_track_angle / _chunk_angle
	var first := floori(u)
	var needed := ceili(road_length / chunk_length) + 1
	var pieces: Array = street.ground
	while pieces.size() < needed:
		var mi := MeshInstance3D.new()
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		street.root.add_child(mi)
		pieces.append(mi)
	for n in needed:
		# Front street runs toward higher angles (-Z), back toward lower.
		var j: int = first + n if dir < 0 else first - n
		var mi: MeshInstance3D = pieces[n]
		mi.mesh = _ground_chunks[posmod(j, GROUND_CHUNKS)]
		# The piece's two ends, as distances walked out along the street.
		var flat_z := road_radius * (junction_track_angle - j * _chunk_angle)
		var out_a := flat_z * dir
		var out_b := (flat_z - chunk_length) * dir
		var start := _start(dir)
		var z_a := start.y + dir * _squashed(out_a)
		var z_b := start.y + dir * _squashed(out_b)
		var y_a := start.x + _height_at(out_a)
		var y_b := start.x + _height_at(out_b)
		var size := _size_at((out_a + out_b) * 0.5)
		# Shrink across and up by the perspective size; stretch along the
		# street (and shear down for the bend) so both ends land exactly
		# where the neighbouring pieces start: no gaps or overlaps.
		var basis := Basis(Vector3(size, 0, 0), Vector3(0, size, 0), Vector3(0, -(y_b - y_a) / chunk_length, (z_b - z_a) / -chunk_length))
		# Mesh y is the distance from the cylinder axis (about road_radius).
		mi.transform = Transform3D(basis, Vector3(0, y_a - size * road_radius, z_a))
		mi.visible = maxf(out_a, out_b) > -chunk_length

func _place_houses(street: Dictionary, junction_track_angle: float) -> void:
	if _house_templates.is_empty():
		return
	var dir: int = street.direction
	# Distance along the endless virtual street at the junction.
	var junction_d := road_radius * junction_track_angle
	var near_d: float
	var far_d: float
	if dir < 0:
		near_d = junction_d - sink_distance
		far_d = junction_d + house_distance
	else:
		near_d = junction_d - house_distance
		far_d = junction_d + sink_distance
	var wanted := {}
	for side in house_roots.size():
		var slots := _slots_between(side, near_d, far_d)
		for slot in slots:
			var key := "%d:%d" % [side, slot]
			wanted[key] = true
			var entry: Dictionary = _sequences[side][slot]
			var template: Dictionary = _house_templates[entry.template]
			var house: Node3D = street.houses.get(key)
			if house == null:
				house = template.node.duplicate()
				street.root.add_child(house)
				street.houses[key] = house
			var center_d: float = entry.start + template.length * 0.5
			# Distance past the junction, out along this street.
			var out: float = (center_d - junction_d) * -dir
			var near_edge: float = out - template.length * 0.5
			var far_edge: float = out + template.length * 0.5
			var drop := 0.0
			var tall: float = template.height + 2.0
			if near_edge < 0.0:
				drop = tall * clampf(-near_edge / sink_distance, 0.0, 1.0)
			var to_end: float = house_distance - far_edge
			if to_end < rise_distance:
				drop = maxf(drop, tall * clampf(1.0 - to_end / rise_distance, 0.0, 1.0))
			house.visible = drop < tall
			# Shrink the house for perspective and stand it on the street.
			# Its x is scaled too, so houses slide outward as they near.
			var size := _size_at(out)
			var start := _start(dir)
			var base := Vector3(0, road_radius, template.z_center)
			var target := Vector3(0, start.x + _height_at(out) - drop * size, start.y + dir * _squashed(out))
			house.transform = Transform3D(Basis.from_scale(Vector3.ONE * size), target - base * size)
	for key in street.houses.keys():
		if not wanted.has(key):
			street.houses[key].queue_free()
			street.houses.erase(key)

## Start of a far street, relative to the cylinder axis: (height, z).
## dir = -1 for the street ahead (-Z), +1 for the one behind.
func _start(dir: int) -> Vector2:
	var angle := deg_to_rad(junction_angle_deg)
	var r := road_radius - start_sink
	return Vector2(r * cos(angle), dir * r * sin(angle))

## Perspective size (1 = full size) at a distance walked out along the
## street from its start.
func _size_at(out: float) -> float:
	return 1.0 if out <= 0.0 else perspective_distance / (perspective_distance + out)

## Where that distance actually ends up after the shrinking: the sum of
## all the shrunken bits before it (the integral of _size_at).
func _squashed(out: float) -> float:
	return out if out <= 0.0 else perspective_distance * log(1.0 + out / perspective_distance)

## How far below the start the street is at that distance (it bends
## gently down over bend_radius, measured on the squashed distance).
func _height_at(out: float) -> float:
	var d := maxf(0.0, _squashed(out))
	return -d * d / (2.0 * bend_radius)

## Slot indices on one side whose houses overlap [from_d, to_d] along
## the virtual street. Houses are generated lazily, outward from slot 0,
## each picked at random from that side's templates and butted up
## against the previous one.
func _slots_between(side: int, from_d: float, to_d: float) -> Array:
	var seq: Dictionary = _sequences[side]
	var bounds: Array = _seq_bounds[side]
	var candidates := []
	for i in _house_templates.size():
		if _house_templates[i].side == side:
			candidates.append(i)
	if candidates.is_empty():
		return []
	if seq.is_empty():
		seq[0] = {"template": _pick(side, 0, candidates), "start": 0.0}
		bounds[0] = 0
		bounds[1] = 0
	# Extend forward.
	while _end_of(seq[bounds[1]]) < to_d:
		var prev: Dictionary = seq[bounds[1]]
		bounds[1] += 1
		seq[bounds[1]] = {"template": _pick(side, bounds[1], candidates), "start": _end_of(prev) + house_gap}
	# Extend backward.
	while seq[bounds[0]].start > from_d:
		bounds[0] -= 1
		var t := _pick(side, bounds[0], candidates)
		seq[bounds[0]] = {"template": t, "start": seq[bounds[0] + 1].start - house_gap - _house_templates[t].length}
	var result := []
	for slot in range(bounds[0], bounds[1] + 1):
		var entry: Dictionary = seq[slot]
		if _end_of(entry) >= from_d and entry.start <= to_d:
			result.append(slot)
	return result

func _end_of(entry: Dictionary) -> float:
	return entry.start + _house_templates[entry.template].length

func _pick(side: int, slot: int, candidates: Array) -> int:
	var rng := RandomNumberGenerator.new()
	rng.seed = hash([random_seed, side, slot])
	return candidates[rng.randi_range(0, candidates.size() - 1)]

func _exit_tree() -> void:
	# Templates are kept outside the scene tree, so free them by hand.
	for template in _house_templates:
		if is_instance_valid(template.node):
			template.node.free()
	_house_templates.clear()

