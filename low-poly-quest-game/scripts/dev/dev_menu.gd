extends CanvasLayer

## Developer menu (autoload "DevMenu"). Press Shift+M in any scene to open
## or close it. The mouse is freed while it's open.
##
##   Spawn       Vespa, kid's bicycle or chopper (in front of you), the
##               duffle bag package, the
##               watch HUD clock
##   Time        scrub the day/night clock, pause it, jump an hour
##   Show/hide   every big piece of the current scene (houses, grass and
##               trees, clouds, landscape, signs' parents, HUD text...)
##
## The list of things to show/hide is rebuilt each time the menu opens, so
## new nodes added to the scene show up on their own. It only runs in debug
## builds (playing from the editor) unless enabled_in_release is on.

const WATCH_HUD_SCENE := preload("res://scenes/ui/watch_hud.tscn")

@export var enabled_in_release: bool = false

var _panel: PanelContainer
var _toggle_list: VBoxContainer
var _package_check: CheckButton
var _watch_check: CheckButton
var _time_slider: HSlider
var _time_label: Label
var _pause_check: CheckButton
var _status: Label
var _watch_hud: WatchHUD
var _mouse_before := Input.MOUSE_MODE_CAPTURED
var _syncing := false

func _ready() -> void:
	layer = 100
	process_mode = Node.PROCESS_MODE_ALWAYS
	if not OS.is_debug_build() and not enabled_in_release:
		set_process_input(false)
		return
	_build_ui()
	_panel.visible = false
	if has_node("/root/PackageState"):
		PackageState.changed.connect(func(_v): _sync_controls())

func _input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key and key.pressed and not key.echo and key.physical_keycode == KEY_M and key.shift_pressed:
		toggle()
		get_viewport().set_input_as_handled()

func is_open() -> bool:
	return _panel != null and _panel.visible

func toggle() -> void:
	if is_open():
		close()
	else:
		open()

func open() -> void:
	_rebuild_toggles()
	_sync_controls()
	_status.text = ""
	_panel.visible = true
	_mouse_before = Input.mouse_mode
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE

func close() -> void:
	_panel.visible = false
	Input.mouse_mode = _mouse_before

func _process(_delta: float) -> void:
	if is_open():
		_sync_time()

# --- Actions ---------------------------------------------------------------------

func spawn_vespa() -> void:
	_spawn(&"spawn_vespa", "Vespa")

func spawn_bicycle() -> void:
	_spawn(&"spawn_bicycle", "Bicycle")

func spawn_chopper() -> void:
	_spawn(&"spawn_chopper", "Chopper")

func _spawn(method: StringName, label: String) -> void:
	var spawner := _find_with_method(method)
	if spawner == null:
		_status.text = "No vehicle spawner in this scene."
		return
	if spawner.has_method(&"get_current_vespa") and spawner.get_current_vespa() != null:
		_status.text = "Get off first."
		return
	spawner.call(method)
	_status.text = "%s spawned in front of you. Press E to ride." % label

func set_package(on: bool) -> void:
	if has_node("/root/PackageState"):
		PackageState.has_package = on

## Shows or hides the watch HUD clock. It lives under this menu, so it
## stays on screen across scene changes.
func set_watch_hud(on: bool) -> void:
	if on and _watch_hud == null:
		_watch_hud = WATCH_HUD_SCENE.instantiate() as WatchHUD
		add_child(_watch_hud)
	elif not on and _watch_hud:
		_watch_hud.queue_free()
		_watch_hud = null

func _cycle() -> DayNightCycle:
	return get_tree().get_first_node_in_group(&"day_night_cycle") as DayNightCycle

# --- UI ----------------------------------------------------------------------------

func _build_ui() -> void:
	_panel = PanelContainer.new()
	_panel.name = "DevMenuPanel"
	_panel.position = Vector2(16, 16)
	_panel.custom_minimum_size = Vector2(340, 0)
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.08, 0.08, 0.1, 0.88)
	style.set_corner_radius_all(8)
	style.set_content_margin_all(12)
	_panel.add_theme_stylebox_override("panel", style)
	add_child(_panel)

	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 6)
	_panel.add_child(col)

	var title := Label.new()
	title.text = "Developer menu   (Shift+M to close)"
	title.add_theme_font_size_override("font_size", 18)
	col.add_child(title)

	col.add_child(_header("Spawn"))
	var vespa_btn := Button.new()
	vespa_btn.text = "Spawn Vespa"
	vespa_btn.pressed.connect(spawn_vespa)
	var bike_btn := Button.new()
	bike_btn.text = "Spawn bicycle"
	bike_btn.pressed.connect(spawn_bicycle)
	var chopper_btn := Button.new()
	chopper_btn.text = "Spawn chopper"
	chopper_btn.pressed.connect(spawn_chopper)
	var spawn_row := HBoxContainer.new()
	for b in [vespa_btn, bike_btn, chopper_btn]:
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		spawn_row.add_child(b)
	col.add_child(spawn_row)
	_package_check = _check("Carry package (duffle bag)", set_package)
	col.add_child(_package_check)
	_watch_check = _check("Watch HUD clock", set_watch_hud)
	col.add_child(_watch_check)

	col.add_child(_header("Time"))
	var time_row := HBoxContainer.new()
	_time_slider = HSlider.new()
	_time_slider.min_value = 0.0
	_time_slider.max_value = 1.0
	_time_slider.step = 0.001
	_time_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_time_slider.value_changed.connect(func(v: float):
		if not _syncing and _cycle():
			_cycle().time_of_day = v)
	time_row.add_child(_time_slider)
	_time_label = Label.new()
	_time_label.custom_minimum_size.x = 64
	time_row.add_child(_time_label)
	col.add_child(time_row)
	var time_btns := HBoxContainer.new()
	_pause_check = _check("Pause clock", func(on: bool):
		if _cycle():
			_cycle().paused = on)
	time_btns.add_child(_pause_check)
	var hour_btn := Button.new()
	hour_btn.text = "+1 hour"
	hour_btn.pressed.connect(func():
		if _cycle():
			_cycle().time_of_day += 1.0 / 24.0)
	time_btns.add_child(hour_btn)
	col.add_child(time_btns)

	col.add_child(_header("Show / hide"))
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0, 320)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_toggle_list = VBoxContainer.new()
	_toggle_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(_toggle_list)
	col.add_child(scroll)

	_status = Label.new()
	_status.modulate = Color(1.0, 0.85, 0.4)
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD
	col.add_child(_status)

func _header(text: String) -> Label:
	var l := Label.new()
	l.text = text.to_upper()
	l.modulate = Color(0.65, 0.7, 0.8)
	l.add_theme_font_size_override("font_size", 13)
	return l

func _check(text: String, on_toggle: Callable) -> CheckButton:
	var c := CheckButton.new()
	c.text = text
	c.toggled.connect(func(on: bool):
		if not _syncing:
			on_toggle.call(on))
	return c

func _sync_controls() -> void:
	if _panel == null:
		return
	_syncing = true
	_package_check.button_pressed = has_node("/root/PackageState") and PackageState.has_package
	_watch_check.button_pressed = _watch_hud != null
	var c := _cycle()
	_pause_check.disabled = c == null
	_time_slider.editable = c != null
	if c:
		_pause_check.button_pressed = c.paused
	_syncing = false
	_sync_time()

func _sync_time() -> void:
	var c := _cycle()
	_syncing = true
	if c:
		_time_slider.value = c.time_of_day
		_time_label.text = "%s  d%d" % [c.get_clock_text(), c.day]
	else:
		_time_label.text = "no clock"
	_syncing = false

## One checkbox per big piece of the scene: the scene's own children,
## the rolling street's children (houses, grass + trees, road...) and any
## on-screen text layers.
func _rebuild_toggles() -> void:
	for child in _toggle_list.get_children():
		child.queue_free()
	var scene := get_tree().current_scene
	if scene == null:
		return
	var seen := {}
	for node in scene.get_children():
		_add_toggle(node, "", seen)
		if node is CylinderTrack:
			for sub in node.get_children():
				_add_toggle(sub, "    ", seen)
	for layer_node in scene.find_children("*", "CanvasLayer", true, false):
		var owner_name := String(layer_node.get_parent().name)
		_add_toggle(layer_node, "", seen, owner_name + " HUD")

func _add_toggle(node: Node, indent: String, seen: Dictionary, label := "") -> void:
	if seen.has(node) or not (node is Node3D or node is CanvasLayer or node is CanvasItem):
		return
	if node is Camera3D:
		return
	# Skip pure collision/logic nodes: toggling them would show nothing.
	if node is Node3D and not node is VisualInstance3D \
			and node.find_children("*", "VisualInstance3D", true, false).is_empty():
		return
	seen[node] = true
	var c := CheckButton.new()
	c.text = indent + (label if label != "" else String(node.name))
	c.button_pressed = node.visible
	c.toggled.connect(func(on: bool):
		if is_instance_valid(node):
			node.visible = on)
	_toggle_list.add_child(c)

func _find_with_method(method: StringName) -> Node:
	var scene := get_tree().current_scene
	if scene == null:
		return null
	if scene.has_method(method):
		return scene
	for node in scene.find_children("*", "", true, false):
		if node.has_method(method):
			return node
	return null
