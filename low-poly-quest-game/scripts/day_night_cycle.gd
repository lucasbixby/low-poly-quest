@tool
extends Node3D
class_name DayNightCycle

## Looping day/night cycle: moves a big low-poly sun (and a moon opposite
## it) across the sky, turns the DirectionalLight3D with it, and colours
## the low-poly sky, the light, the ambient light and the clouds by time
## of day. One full day (sunrise, noon, sunset, night) takes
## `day_length_seconds`, 10 minutes by default, then it loops.
##
## time_of_day runs 0..1: 0 = midnight, 0.25 = sunrise, 0.5 = noon,
## 0.75 = sunset. Set it in the Inspector to preview any time in the
## editor; in the game it starts there and keeps going.
##
## The sun and moon are generated meshes that follow the camera, so they
## behave like they're infinitely far away. The sky itself is
## assets/world/sky/low_poly_sky.gdshader on the WorldEnvironment's Sky.
##
## Hold T while playing (debug builds) to fast-forward time.

signal hour_changed(hour: int)
## Emitted when the clock passes midnight.
signal day_changed(day: int)

## Which day it is, counting from 1. Goes up each time the clock passes
## midnight while the game runs (the watch HUD shows it).
var day: int = 1

@export_group("Time")
## Where the day is: 0 = midnight, 0.25 = sunrise, 0.5 = noon,
## 0.75 = sunset.
@export_range(0.0, 1.0, 0.001) var time_of_day: float = 0.3:
	set(v):
		time_of_day = wrapf(v, 0.0, 1.0)
		if is_inside_tree() and not _ticking:
			_apply(true)
## Real seconds for one full day and night.
@export var day_length_seconds: float = 600.0
## Stop the clock (the sky stays at time_of_day).
@export var paused: bool = false
## How much faster time runs while T is held (debug builds only).
@export var fast_forward_multiplier: float = 40.0

@export_group("Nodes")
@export var sun_light: DirectionalLight3D
@export var world_environment: WorldEnvironment
## Clouds to tint with the time of day (CloudRing or DistantClouds,
## anything with a `tint` property).
@export var clouds: Array[Node3D] = []
## Horizon landscapes (HorizonLandscape) to tint, and whose haze colour
## follows the sky's horizon colour.
@export var landscapes: Array[Node3D] = []

@export_group("Sun path")
## Compass direction the sun rises from, in degrees around the vertical.
## 0 = rises behind the player's start view and sets ahead of it.
@export_range(-180.0, 180.0) var sunrise_direction_degrees: float = 0.0:
	set(v):
		sunrise_direction_degrees = v
		if is_inside_tree():
			_apply(true)
## How far the sun's arc leans to one side of straight overhead, in
## degrees (0 = right over the top at noon).
@export_range(-80.0, 80.0) var arc_tilt_degrees: float = 28.0:
	set(v):
		arc_tilt_degrees = v
		if is_inside_tree():
			_apply(true)

@export_group("Sun and moon")
## How far away the sun and moon are drawn. Anything meant to hide them
## (horizon landscape, distant clouds) must be closer than this, and the
## camera's Far must be farther.
@export var sun_distance: float = 2400.0:
	set(v):
		sun_distance = v
		_place_bodies()
## Size of the sun in the sky, in degrees across. The real sun is 0.5;
## this one's meant to be big.
@export var sun_size_degrees: float = 9.0:
	set(v):
		sun_size_degrees = v
		_place_bodies()
@export var moon_size_degrees: float = 5.0:
	set(v):
		moon_size_degrees = v
		_place_bodies()
@export var sun_color: Color = Color(1.0, 0.92, 0.3)
@export var sun_rim_color: Color = Color(1.0, 0.66, 0.1)
@export var moon_color: Color = Color(0.93, 0.94, 1.0)
@export var moon_rim_color: Color = Color(0.62, 0.66, 0.8)

@export_group("Light")
## Sun light strength at noon.
@export var sun_energy: float = 1.15
## Moonlight strength at night.
@export var moon_energy: float = 0.3
@export var moon_light_color: Color = Color(0.62, 0.7, 1.0)
## Ambient light strength by day and by night.
@export var day_ambient: float = 1.0
@export var night_ambient: float = 0.8

@export_group("Colors")
## Each gradient goes from deep night (left) through the sun on the
## horizon (one third in) to high sun (right). See _sun_height01().
@export var zenith_colors: Gradient = _gradient([
	[0.0, Color(0.02, 0.03, 0.09)],
	[0.24, Color(0.07, 0.09, 0.24)],
	[0.33, Color(0.24, 0.32, 0.6)],
	[0.45, Color(0.26, 0.5, 0.88)],
	[1.0, Color(0.2, 0.5, 0.93)]])
@export var horizon_colors: Gradient = _gradient([
	[0.0, Color(0.08, 0.1, 0.22)],
	[0.24, Color(0.26, 0.22, 0.4)],
	[0.33, Color(0.98, 0.58, 0.36)],
	[0.4, Color(0.98, 0.8, 0.62)],
	[0.55, Color(0.74, 0.86, 0.96)],
	[1.0, Color(0.68, 0.84, 0.98)]])
@export var glow_colors: Gradient = _gradient([
	[0.0, Color(0.4, 0.25, 0.4)],
	[0.33, Color(1.0, 0.5, 0.22)],
	[1.0, Color(1.0, 0.86, 0.6)]])
@export var light_colors: Gradient = _gradient([
	[0.33, Color(1.0, 0.52, 0.28)],
	[0.45, Color(1.0, 0.86, 0.7)],
	[1.0, Color(1.0, 0.98, 0.94)]])
@export var cloud_tints: Gradient = _gradient([
	[0.0, Color(0.2, 0.23, 0.36)],
	[0.24, Color(0.4, 0.36, 0.52)],
	[0.33, Color(1.0, 0.7, 0.6)],
	[0.45, Color(1.08, 1.03, 1.0)],
	[1.0, Color(1.12, 1.12, 1.12)]])
@export var landscape_tints: Gradient = _gradient([
	[0.0, Color(0.16, 0.19, 0.32)],
	[0.24, Color(0.3, 0.28, 0.42)],
	[0.33, Color(0.92, 0.66, 0.56)],
	[0.45, Color(1.0, 0.94, 0.88)],
	[1.0, Color(1.0, 1.0, 1.0)]])

@export_group("Performance")
## The sky's lighting is recomputed when its colours change, so they're
## updated this often (seconds) rather than every frame. The sun, moon
## and light still move every frame.
@export var sky_update_interval: float = 0.25

var _sun: MeshInstance3D
var _sun_halo: MeshInstance3D
var _moon: MeshInstance3D
var _sun_mat: ShaderMaterial
var _moon_mat: ShaderMaterial
var _halo_mat: ShaderMaterial
var _sky_timer := 0.0
var _last_hour := -1
var _sun_dir := Vector3.UP
var _ticking := false

func _ready() -> void:
	add_to_group(&"day_night_cycle")
	_build_bodies()
	_apply(true)

## The hour on a 24-hour clock (0..23).
func get_hour() -> int:
	return int(floor(time_of_day * 24.0)) % 24

## "07:30"-style clock text.
func get_clock_text() -> String:
	var minutes := int(floor(time_of_day * 24.0 * 60.0))
	return "%02d:%02d" % [(minutes / 60) % 24, minutes % 60]

## True between sunset and sunrise.
func is_night() -> bool:
	return _sun_dir.y < 0.0

## How high the sun is, in degrees (negative = below the horizon). Street
## lights use this to switch on a little before sunset.
func sun_elevation_degrees() -> float:
	return rad_to_deg(asin(clampf(_sun_dir.y, -1.0, 1.0)))

func _process(delta: float) -> void:
	if Engine.is_editor_hint() or paused or day_length_seconds <= 0.0:
		_place_bodies()
		return
	var speed := 1.0
	if OS.is_debug_build() and Input.is_physical_key_pressed(KEY_T):
		speed = fast_forward_multiplier
	# _ticking stops the setter forcing a full sky update every frame.
	_ticking = true
	var before := time_of_day
	time_of_day = time_of_day + delta * speed / day_length_seconds
	_ticking = false
	if time_of_day < before:
		day += 1
		day_changed.emit(day)
	_sky_timer -= delta
	_apply(_sky_timer <= 0.0)
	if _sky_timer <= 0.0:
		_sky_timer = sky_update_interval / speed

# --- Sun position -------------------------------------------------------------

## Direction towards the sun for a time of day.
func sun_direction(t: float) -> Vector3:
	var a := (t - 0.25) * TAU  # 0 at sunrise, PI/2 at noon, PI at sunset
	var tilt := deg_to_rad(arc_tilt_degrees)
	var rise := Vector3(0, 0, 1)
	var up := Vector3(sin(tilt), cos(tilt), 0.0)
	var d := rise * cos(a) + up * sin(a)
	return Basis(Vector3.UP, deg_to_rad(sunrise_direction_degrees)) * d

## Sun height mapped for the colour gradients: 0 = sun 20 degrees or more
## below the horizon, 1/3 = on the horizon, 1 = 40 degrees or more up.
func _sun_height01() -> float:
	var el := rad_to_deg(asin(clampf(_sun_dir.y, -1.0, 1.0)))
	return clampf((el + 20.0) / 60.0, 0.0, 1.0)

# --- Applying ---------------------------------------------------------------

func _apply(update_sky: bool) -> void:
	_sun_dir = sun_direction(time_of_day).normalized()
	var h := _sun_height01()
	var sun_el := asin(clampf(_sun_dir.y, -1.0, 1.0))
	var moon_dir := -_sun_dir

	# Light: the sun while it's up, the moon once it's well down. Both fade
	# out near the horizon so the switch-over is invisible.
	if sun_light:
		var sun_part := smoothstep(deg_to_rad(-3.0), deg_to_rad(12.0), sun_el)
		var moon_part := smoothstep(deg_to_rad(-3.0), deg_to_rad(15.0), asin(clampf(moon_dir.y, -1.0, 1.0)))
		var use_sun := _sun_dir.y > -0.05
		var dir := _sun_dir if use_sun else moon_dir
		# Keep shadows from going endlessly long at sunrise/sunset.
		if dir.y < 0.12:
			dir = Vector3(dir.x, 0.12, dir.z).normalized()
		var up := Vector3.RIGHT if absf(dir.y) > 0.99 else Vector3.UP
		sun_light.global_basis = Basis.looking_at(-dir, up)
		if use_sun:
			sun_light.light_energy = sun_energy * sun_part
			sun_light.light_color = light_colors.sample(h)
		else:
			sun_light.light_energy = moon_energy * moon_part
			sun_light.light_color = moon_light_color
		sun_light.shadow_enabled = sun_light.light_energy > 0.02

	var night := 1.0 - smoothstep(deg_to_rad(-10.0), deg_to_rad(2.0), sun_el)
	var horizon := horizon_colors.sample(h)

	if _sun_mat:
		# Sink into the horizon haze as it sets.
		var haze := 1.0 - smoothstep(deg_to_rad(-9.0), 0.0, sun_el)
		_sun_mat.set_shader_parameter("haze", haze)
		_sun_mat.set_shader_parameter("haze_color", horizon)
		# Redder and lower near the horizon.
		var low := 1.0 - smoothstep(deg_to_rad(2.0), deg_to_rad(20.0), sun_el)
		_sun_mat.set_shader_parameter("center_color", sun_color.lerp(Color(1.0, 0.72, 0.3), low * 0.6))
		_sun_mat.set_shader_parameter("rim_color", sun_rim_color.lerp(Color(0.95, 0.36, 0.12), low * 0.7))
		_halo_mat.set_shader_parameter("strength", 0.45 * (1.0 - haze) * (1.0 - 0.4 * low))
		_moon_mat.set_shader_parameter("haze", 1.0 - smoothstep(deg_to_rad(-9.0), 0.0, asin(clampf(moon_dir.y, -1.0, 1.0))))
		_moon_mat.set_shader_parameter("haze_color", horizon)
		# The moon is faint in daylight.
		_moon_mat.set_shader_parameter("brightness", lerpf(0.55, 1.0, night))
	_place_bodies()

	var hour := get_hour()
	if hour != _last_hour:
		_last_hour = hour
		hour_changed.emit(hour)

	if not update_sky:
		return
	var tint := cloud_tints.sample(h)
	for c in clouds:
		if c and "tint" in c:
			c.tint = tint
	var land_tint := landscape_tints.sample(h)
	for l in landscapes:
		if l:
			if "tint" in l:
				l.tint = land_tint
			if "haze_color" in l:
				l.haze_color = horizon
	if world_environment and world_environment.environment:
		var env := world_environment.environment
		env.ambient_light_energy = lerpf(day_ambient, night_ambient, night)
		var sky := env.sky
		if sky and sky.sky_material is ShaderMaterial:
			var m := sky.sky_material as ShaderMaterial
			m.set_shader_parameter("zenith_color", zenith_colors.sample(h))
			m.set_shader_parameter("horizon_color", horizon)
			m.set_shader_parameter("below_color", horizon.darkened(0.12))
			m.set_shader_parameter("glow_color", glow_colors.sample(h))
			# Glow strongest with the sun near the horizon.
			var glow := 1.0 - smoothstep(deg_to_rad(4.0), deg_to_rad(35.0), absf(sun_el))
			glow = maxf(glow, 0.18) * smoothstep(deg_to_rad(-16.0), deg_to_rad(-6.0), sun_el)
			m.set_shader_parameter("glow_strength", glow)
			m.set_shader_parameter("sun_direction", _sun_dir)
			m.set_shader_parameter("star_amount", night)

func _place_bodies() -> void:
	if _sun == null:
		return
	var origin := global_position
	if not Engine.is_editor_hint():
		var cam := get_viewport().get_camera_3d()
		if cam:
			origin = cam.global_position
	var sun_r := sun_distance * tan(deg_to_rad(sun_size_degrees) * 0.5)
	var moon_r := sun_distance * tan(deg_to_rad(moon_size_degrees) * 0.5)
	_sun.global_transform = Transform3D(Basis.from_scale(Vector3.ONE * sun_r), origin + _sun_dir * sun_distance)
	_sun_halo.global_transform = Transform3D(Basis.from_scale(Vector3.ONE * sun_r * 2.6), origin + _sun_dir * (sun_distance + sun_r * 2.0))
	_moon.global_transform = Transform3D(Basis.from_scale(Vector3.ONE * moon_r), origin - _sun_dir * sun_distance)

# --- Meshes -----------------------------------------------------------------

func _build_bodies() -> void:
	for child in get_children():
		if child.has_meta("day_night_generated"):
			remove_child(child)
			child.queue_free()
	var body_shader := preload("res://assets/world/sky/sky_body.gdshader")

	_sun_mat = ShaderMaterial.new()
	_sun_mat.shader = body_shader
	_sun_mat.set_shader_parameter("center_color", sun_color)
	_sun_mat.set_shader_parameter("rim_color", sun_rim_color)
	_sun = _body("Sun", _faceted_ball(2, 11), _sun_mat)

	_halo_mat = ShaderMaterial.new()
	_halo_mat.shader = preload("res://assets/world/sky/sun_halo.gdshader")
	_sun_halo = _body("SunHalo", _halo_disc(14, 3), _halo_mat)

	_moon_mat = ShaderMaterial.new()
	_moon_mat.shader = body_shader
	_moon_mat.set_shader_parameter("center_color", moon_color)
	_moon_mat.set_shader_parameter("rim_color", moon_rim_color)
	_moon_mat.set_shader_parameter("brightness", 1.0)
	_moon = _body("Moon", _faceted_ball(1, 5), _moon_mat)

func _body(n: String, mesh: Mesh, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.name = n
	mi.mesh = mesh
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
	mi.set_meta("day_night_generated", true)
	add_child(mi)
	return mi

## Flat-shaded, slightly lumpy icosphere of radius ~1.
static func _faceted_ball(subdivisions: int, seed_value: int) -> ArrayMesh:
	var ico := CloudRing._icosphere()
	var pts: Array[Vector3] = []
	pts.assign(ico[0])
	var faces: PackedInt32Array = ico[1]
	# The cached icosphere is subdivided once; subdivide again if asked.
	if subdivisions >= 2:
		var mids := {}
		var out := PackedInt32Array()
		for i in range(0, faces.size(), 3):
			var a := faces[i]
			var b := faces[i + 1]
			var c := faces[i + 2]
			var ab := _mid(pts, mids, a, b)
			var bc := _mid(pts, mids, b, c)
			var ca := _mid(pts, mids, c, a)
			out.append_array([a, ab, ca, b, bc, ab, c, ca, bc, ab, bc, ca])
		faces = out
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	var moved: Array[Vector3] = []
	for p in pts:
		moved.append(p * rng.randf_range(0.97, 1.03))
	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	for i in range(0, faces.size(), 3):
		# Swap winding for Godot's clockwise front faces.
		var a := moved[faces[i]]
		var b := moved[faces[i + 2]]
		var c := moved[faces[i + 1]]
		var n := (c - a).cross(b - a).normalized()
		verts.append_array([a, b, c])
		normals.append_array([n, n, n])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = normals
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh

static func _mid(pts: Array[Vector3], mids: Dictionary, a: int, b: int) -> int:
	var key := Vector2i(mini(a, b), maxi(a, b))
	if mids.has(key):
		return mids[key]
	pts.append(((pts[a] + pts[b]) * 0.5).normalized())
	mids[key] = pts.size() - 1
	return pts.size() - 1

## Flat disc of radius 1 in the XY plane made of `rings` rings of
## triangles; UV.x is the glow strength, constant per triangle, so the
## halo fades in faceted steps.
static func _halo_disc(segments: int, rings: int) -> ArrayMesh:
	var verts := PackedVector3Array()
	var uvs := PackedVector2Array()
	var ring_pt := func(r: int, s: float) -> Vector3:
		var ang := TAU * s / float(segments)
		var rad := 0.38 + 0.62 * float(r) / float(rings)
		if r == 0:
			rad = 0.0
		return Vector3(cos(ang) * rad, sin(ang) * rad, 0.0)
	for r in rings:
		var strength := pow(1.0 - (float(r) + 0.5) / float(rings), 1.4)
		for s in segments:
			# Every other ring is offset half a segment for a zig-zag edge.
			var off := 0.5 * float(r % 2)
			var a: Vector3 = ring_pt.call(r, s + off)
			var b: Vector3 = ring_pt.call(r, s + 1 + off)
			var c: Vector3 = ring_pt.call(r + 1, s + 0.5 + off)
			var d: Vector3 = ring_pt.call(r + 1, s + 1.5 + off)
			for v in [a, b, c, b, d, c]:
				verts.append(v)
				uvs.append(Vector2(strength, 0.0))
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh

static func _gradient(stops: Array) -> Gradient:
	var g := Gradient.new()
	var offsets := PackedFloat32Array()
	var colors := PackedColorArray()
	for s in stops:
		offsets.append(s[0])
		colors.append(s[1])
	g.offsets = offsets
	g.colors = colors
	return g
