@tool
class_name StreetLight
extends TreeProp

## A low-poly street light that switches itself on at dusk and off at dawn,
## following the DayNightCycle in the scene. Used by
## scenes/props/street_lights/. Made by
## blender_projects/street_lights/make_street_lights.py.
##
## Drag one in anywhere (under CylinderTrack, a house row, or the scene
## root). Like the trees it keeps its real size whatever its parent's scale
## is; use `size` and `turn` from TreeProp to adjust it. The origin is the
## bottom of the post, which goes 0.3 m below it.
##
## The glow comes from the "lamp_glass" material in the model, and the
## light on the ground from the OmniLight3D node(s) under Model. Move
## those lights or change their range/attenuation in the scene if you
## want, but set brightness and colour here (the script drives the
## lights' energy and colour, so values typed on the lights get replaced).
##
## Each lamp waits a small random moment before switching, so a street of
## them comes on one by one instead of all at once.
##
## In the editor the lamps follow the DayNightCycle's time_of_day too, so
## you can drag that slider to see them at night.

enum Mode { AUTO, ALWAYS_ON, ALWAYS_OFF }

## AUTO follows the day/night cycle. ALWAYS_ON / ALWAYS_OFF ignore it.
@export var mode: Mode = Mode.AUTO
## Switch on when the sun drops below this height (degrees), off again
## when it climbs back above it. A few degrees above 0 means the lamps
## come on during sunset, before it's fully dark.
@export_range(-10.0, 20.0, 0.5) var on_below_sun_degrees: float = 4.0
## Colour of the light and of the glowing glass.
@export var light_color: Color = Color(1.0, 0.8, 0.5):
	set(v):
		light_color = v
		_apply_amount()
## Brightness (energy) of each light on the ground when fully on.
@export_range(0.0, 16.0, 0.05) var brightness: float = 6.0:
	set(v):
		brightness = v
		_apply_amount()
## How bright the glass glows when on.
@export_range(0.0, 16.0, 0.1) var glow_strength: float = 4.0:
	set(v):
		glow_strength = v
		_apply_amount()
## Seconds to fade fully on or off.
@export_range(0.0, 5.0, 0.05) var fade_seconds: float = 0.8
## Longest random wait before this lamp switches (seconds of game time).
@export_range(0.0, 10.0, 0.1) var max_random_delay: float = 2.5
## A quick flicker while the lamp warms up.
@export var flicker_on_start: bool = true

var _amount := 0.0          # 0 = off, 1 = fully on
var _want_on := false
var _delay := 0.0
var _flicker := 0.0
var _cycle: Node = null
var _lookup_timer := 0.0
var _lights: Array[Light3D] = []
var _glass: Array[StandardMaterial3D] = []

func _ready() -> void:
	super._ready()
	_collect()
	_want_on = _should_be_on()
	_amount = 1.0 if _want_on else 0.0
	_apply_amount()

func _collect() -> void:
	_lights.clear()
	_glass.clear()
	var model := get_node_or_null("Model")
	if model == null:
		return
	for l in model.find_children("*", "Light3D", true, false):
		_lights.append(l)
	for mi in model.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		if m.mesh == null:
			continue
		for i in m.mesh.get_surface_count():
			var mat := m.mesh.surface_get_material(i)
			if mat is StandardMaterial3D and String(mat.resource_name).begins_with("lamp_glass"):
				# Own copy per lamp so each one can fade on its own.
				var own := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
				own.emission_enabled = true
				m.set_surface_override_material(i, own)
				_glass.append(own)

func _process(delta: float) -> void:
	var want := _should_be_on()
	if want != _want_on:
		_want_on = want
		_delay = 0.0 if Engine.is_editor_hint() else randf() * max_random_delay
		if want and flicker_on_start and not Engine.is_editor_hint():
			_flicker = 0.6
	if _delay > 0.0:
		_delay -= delta
		return
	var target := 1.0 if _want_on else 0.0
	if _amount == target and _flicker <= 0.0:
		return
	if fade_seconds <= 0.0 or Engine.is_editor_hint():
		_amount = target
	else:
		_amount = move_toward(_amount, target, delta / fade_seconds)
	if _flicker > 0.0 and _want_on:
		_flicker -= delta
		_apply_amount(_amount * (0.35 if randf() < 0.35 else 1.0))
	else:
		_flicker = 0.0
		_apply_amount()

func _should_be_on() -> bool:
	match mode:
		Mode.ALWAYS_ON:
			return true
		Mode.ALWAYS_OFF:
			return false
	var cycle := _find_cycle()
	if cycle == null:
		return false
	return cycle.sun_elevation_degrees() < on_below_sun_degrees

func _find_cycle() -> Node:
	if is_instance_valid(_cycle) and _cycle.is_inside_tree():
		return _cycle
	_cycle = null
	_lookup_timer -= get_process_delta_time()
	if _lookup_timer > 0.0 or not is_inside_tree():
		return null
	_lookup_timer = 1.0
	var c := get_tree().get_first_node_in_group(&"day_night_cycle")
	if c != null and c.has_method("sun_elevation_degrees"):
		_cycle = c
	return _cycle

func _apply_amount(shown: float = -1.0) -> void:
	if shown < 0.0:
		shown = _amount
	for l in _lights:
		if not is_instance_valid(l):
			continue
		l.light_color = light_color
		l.light_energy = brightness * shown
		l.visible = shown > 0.001
	for g in _glass:
		g.emission = light_color
		g.emission_energy_multiplier = glow_strength * shown
