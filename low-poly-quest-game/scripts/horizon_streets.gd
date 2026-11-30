extends Node3D
class_name HorizonStreets

## Makes the street look like it keeps going past the horizon.
##
## The real street is a ring around the CylinderTrack, so from the
## camera it curves away and drops out of sight a short way ahead and
## behind. This node builds two straight, flat streets in the world:
## one starting just past the front horizon and running off into the
## distance, one doing the same behind you. Each is made from the
## game's own assets:
##   - the road, sidewalks and grass ground are the cylinder's own
##     meshes "unrolled" flat, so the texture matches exactly and lines
##     up with the cylinder road where they meet;
##   - the houses are random picks from the house models on the track,
##     placed next to each other on both sides.
##
## Everything slides toward you at your walking speed as you walk
## forward (and away when you walk back). Where a far street meets the
## cylinder, just past what the camera can see, houses sink down into
## the cylinder and disappear; at the far end new ones rise up out of
## the distance. Walking backward does the opposite, and the same
## houses come back: the layout is fixed by random_seed, not rerolled.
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
## How far around the cylinder (degrees from the top) each far street
## joins it. Must be past the horizon the camera sees, so the joint
## and the sinking houses stay hidden.
@export_range(20.0, 80.0) var junction_angle_deg: float = 42.0
## Pushes both far streets this many times further away from the
## camera, scaled up by the same amount, every frame. From the camera
## they look exactly the same (everything stays on the same line of
## sight), but they are physically out past the cylinder's own houses,
## so the houses coming toward you can never cut through the houses
## rolling over the horizon. 1 = off.
@export_range(1.0, 10.0) var depth_scale: float = 3.0
## Shape of each far street, so it reads as a small detail low on the
## horizon instead of a road carrying straight on from the hump.
## (All distances are before depth_scale.)
##   street_gap: how far out past the joint each street begins.
##     Nothing is drawn closer than that, so the street looks far away
##     and small, just peeking over the hump.
##   street_drop: how far below the joint with the cylinder each
##     street starts, so it sits lower than the hump you stand on.
##     Pair it with street_gap so the start is just hidden by the hump.
##   bend_radius: the street curves down as it goes away from you, like
##     a much bigger, gentler version of the cylinder, so it shows as a
##     short stretch of road and rooftops dipping over its own horizon.
##     Smaller = curves away sooner (less road visible).
@export var street_gap: float = 150.0
@export var street_drop: float = 60.0
@export var bend_radius: float = 500.0
## How far each street's road goes, and how far out houses appear.
@export var road_length: float = 900.0
@export var house_distance: float = 700.0
## Houses rise out of the ground over this distance at the far end,
## and sink over sink_distance past the junction.
@export var rise_distance: float = 60.0
@export var sink_distance: float = 30.0
@export var house_gap: float = 0.5
@export var random_seed: int = 1234

## Unrolled ground is cut into this many pieces around the circle.
const GROUND_CHUNKS := 8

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
		# Street origin = where it meets the cylinder. y is shifted so a
		# point at road_radius on the cylinder lands on the flat street.
		root.position = Vector3(
			cylinder_track.position.x,
			cylinder_track.position.y + road_radius * cos(junction) - road_radius,
			cylinder_track.position.z + dir * road_radius * sin(junction))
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
		var near_z := road_radius * (junction_track_angle - j * _chunk_angle)
		var far_z := near_z - chunk_length
		var near_y := _height_at(near_z * dir)
		var far_y := _height_at(far_z * dir)
		# Shear (not rotate) each piece so its two ends sit exactly on the
		# curve: the pieces then meet with no gaps or overlaps.
		var shear := Basis(Vector3.RIGHT, Vector3.UP, Vector3(0, -(far_y - near_y) / chunk_length, 1))
		mi.transform = Transform3D(shear, Vector3(0, near_y, near_z))
		mi.visible = maxf(near_z * dir, far_z * dir) > street_gap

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
			if near_edge < street_gap:
				drop = tall * clampf((street_gap - near_edge) / sink_distance, 0.0, 1.0)
			var to_end: float = house_distance - far_edge
			if to_end < rise_distance:
				drop = maxf(drop, tall * clampf(1.0 - to_end / rise_distance, 0.0, 1.0))
			house.visible = drop < tall
			# Stand the house on the curved street, leaning with the slope.
			var target_z: float = road_radius * junction_track_angle - center_d
			var slope := _slope_at(out) * dir
			var tilt := Basis(Vector3.RIGHT, atan(-slope))
			var base := Vector3(0, road_radius, template.z_center)
			var target := Vector3(0, road_radius + _height_at(out) - drop, target_z)
			house.transform = Transform3D(tilt, target - tilt * base)
	for key in street.houses.keys():
		if not wanted.has(key):
			street.houses[key].queue_free()
			street.houses.erase(key)

## Height of the far street (relative to the joint) at a distance out
## from the joint: street_drop below it where the street begins
## (street_gap out), curving down further the further out it goes.
func _height_at(out: float) -> float:
	var o := maxf(0.0, out - street_gap)
	return -street_drop - o * o / (2.0 * bend_radius)

## Rise of the street per metre going outward.
func _slope_at(out: float) -> float:
	return -maxf(0.0, out - street_gap) / bend_radius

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

