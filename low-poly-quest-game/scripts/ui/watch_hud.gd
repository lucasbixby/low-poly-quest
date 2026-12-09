extends CanvasLayer
class_name WatchHUD

## The red digital watch in the bottom-right corner of the screen that shows
## the in-game time from the DayNightCycle.
##
## The watch is a real 3D model (assets/ui/watch/watch_hud.glb, built by
## blender_projects/watch/make_watch.py -- --hud) drawn by its own little
## orthographic camera in a transparent SubViewport on top of the game.
## Its LCD is a 7-segment display: every segment is its own mesh and this
## script switches them on and off.
##   big row   hours:minutes (12-hour by default), blinking colon
##   top row   sun or moon icon, and the day number (DayNightCycle.day)
##
## Drop scenes/ui/watch_hud.tscn into any scene, or switch it on from the
## developer menu (Shift+M). It finds the DayNightCycle on its own.

const WATCH_SCENE := preload("res://assets/ui/watch/watch_hud.glb")

const DIGIT_SEGMENTS := {
	0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg",
	5: "acdfg", 6: "acdefg", 7: "abc", 8: "abcdefg", 9: "abcdfg",
}

## Leave empty to use the first DayNightCycle in the scene tree.
@export var cycle: DayNightCycle
## How much of the watch model fits from the bottom to the top of the
## screen, in model units (the case is about 2.2 across). Smaller = bigger watch.
@export var view_height: float = 5.96
## Where the bottom-right corner of the screen sits, relative to the middle
## of the watch face, in model units. Matches the Blender preview renders.
@export var corner := Vector2(0.92, -1.0)
## 12-hour clock ("7:05") or 24-hour ("19:05").
@export var twelve_hour: bool = true
@export var blink_colon: bool = true
@export_group("LCD colours")
@export var lcd_digit_color := Color(1.0, 0.8, 0.42)
@export var lcd_ghost_color := Color(0.13, 0.135, 0.14)
@export var lcd_glass_color := Color(0.075, 0.08, 0.085)

var _container: SubViewportContainer
var _viewport: SubViewport
var _camera: Camera3D
var _watch: Node3D
var _digits := {}   # "Hour10" -> {"a": Node3D, ...}
var _colon: Node3D
var _sun_icon: Node3D
var _moon_icon: Node3D

func _ready() -> void:
	layer = 5
	_container = SubViewportContainer.new()
	_container.name = "WatchView"
	_container.stretch = true
	_container.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_container.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(_container)

	_viewport = SubViewport.new()
	_viewport.transparent_bg = true
	_viewport.own_world_3d = true
	_viewport.msaa_3d = Viewport.MSAA_4X
	_container.add_child(_viewport)

	_camera = Camera3D.new()
	_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	_camera.keep_aspect = Camera3D.KEEP_HEIGHT
	_camera.size = view_height
	_camera.near = 1.0
	_camera.far = 60.0
	_camera.environment = _make_environment()
	_viewport.add_child(_camera)
	_camera.current = true

	_add_light(Vector3(-4, 5, 6), 1.05)     # key, upper left in front
	_add_light(Vector3(6, 1, 5), 0.35)     # fill from the right
	_add_light(Vector3(2, 4, -5), 0.35)     # rim from behind

	_watch = WATCH_SCENE.instantiate()
	_viewport.add_child(_watch)
	_tune_materials(_watch)
	_find_segments()
	_place_camera()
	_update_display()

func _process(_delta: float) -> void:
	_place_camera()
	_update_display()

## The time the watch shows, as "h:mm" text (handy for other UI).
func get_display_text() -> String:
	var t := _time_of_day()
	var minutes := int(floor(t * 24.0 * 60.0)) % (24 * 60)
	return "%d:%02d" % [_display_hour(minutes / 60), minutes % 60]

func _place_camera() -> void:
	var size := _viewport.size
	var aspect := float(size.x) / maxf(1.0, float(size.y))
	_camera.size = view_height
	_camera.position = Vector3(corner.x - view_height * aspect * 0.5,
		corner.y + view_height * 0.5, 20.0)

func _update_display() -> void:
	var c := _get_cycle()
	var t := _time_of_day()
	var minutes := int(floor(t * 24.0 * 60.0)) % (24 * 60)
	var hour := _display_hour(minutes / 60)
	_set_digit("Hour10", hour / 10 if hour >= 10 else -1)
	_set_digit("Hour1", hour % 10)
	_set_digit("Min10", (minutes % 60) / 10)
	_set_digit("Min1", minutes % 10)
	var day := (c.day if c else 1) % 100
	_set_digit("Day10", day / 10)
	_set_digit("Day1", day % 10)
	var night := c.is_night() if c else false
	if _sun_icon:
		_sun_icon.visible = not night
	if _moon_icon:
		_moon_icon.visible = night
	if _colon:
		_colon.visible = not blink_colon or (Time.get_ticks_msec() / 500) % 2 == 0

func _display_hour(h24: int) -> int:
	if not twelve_hour:
		return h24
	return (h24 + 11) % 12 + 1

func _time_of_day() -> float:
	var c := _get_cycle()
	return c.time_of_day if c else 0.5

func _get_cycle() -> DayNightCycle:
	if cycle == null or not is_instance_valid(cycle):
		cycle = get_tree().get_first_node_in_group(&"day_night_cycle") as DayNightCycle
	return cycle

## value -1 blanks the digit.
func _set_digit(prefix: String, value: int) -> void:
	var segs: Dictionary = _digits.get(prefix, {})
	var lit: String = DIGIT_SEGMENTS.get(value, "")
	for k in segs:
		(segs[k] as Node3D).visible = lit.contains(k)

func _find_segments() -> void:
	for prefix in ["Hour10", "Hour1", "Min10", "Min1", "Day10", "Day1"]:
		var segs := {}
		for k in "abcdefg":
			var n := _watch.find_child("%s_%s" % [prefix, k], true, false) as Node3D
			if n:
				segs[k] = n
		_digits[prefix] = segs
	_colon = _watch.find_child("Colon", true, false) as Node3D
	_sun_icon = _watch.find_child("IconSun", true, false) as Node3D
	_moon_icon = _watch.find_child("IconMoon", true, false) as Node3D
	if _digits["Min1"].is_empty():
		push_warning("WatchHUD: no LCD segments found in watch_hud.glb")

## Tune the imported materials so the watch reads like the Blender renders:
## the glossy metal dial looks almost black with nothing to reflect, and the
## LCD needs a dark glass, faint unlit segments and warm gold lit segments.
func _tune_materials(root: Node) -> void:
	var cache := {}
	for node in root.find_children("*", "MeshInstance3D", true, false):
		var mi := node as MeshInstance3D
		for i in mi.mesh.get_surface_count():
			var mat := mi.mesh.surface_get_material(i) as BaseMaterial3D
			if mat == null:
				continue
			if not cache.has(mat):
				cache[mat] = _tuned(mat)
			if cache[mat] != mat:
				mi.set_surface_override_material(i, cache[mat])

func _tuned(mat: BaseMaterial3D) -> BaseMaterial3D:
	var n := mat.resource_name
	var m := mat.duplicate() as BaseMaterial3D
	if n.begins_with("lcd_digit"):
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.albedo_color = lcd_digit_color
		m.emission_enabled = false
	elif n.begins_with("lcd_ghost"):
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.albedo_color = lcd_ghost_color
	elif n == "lcd" or n.begins_with("lcd."):
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.albedo_color = lcd_glass_color
	elif mat.metallic > 0.3:
		m.metallic = 0.25
		m.roughness = 0.35
	else:
		return mat
	return m

func _make_environment() -> Environment:
	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.82, 0.84, 0.9)
	env.ambient_light_energy = 0.35
	env.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	return env

func _add_light(from: Vector3, energy: float) -> void:
	var light := DirectionalLight3D.new()
	light.light_energy = energy
	_viewport.add_child(light)
	light.look_at_from_position(from, Vector3.ZERO, Vector3.UP if absf(from.normalized().y) < 0.99 else Vector3.FORWARD)
