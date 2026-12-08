extends Node

## Whether the player is carrying a package (autoload "PackageState").
##
## When true the chimp shows the blue duffle bag: in its right hand while
## walking or standing, slung on its back while sprinting or riding the
## Vespa (see PackageCarrier).
##
## There's no pickup yet, so for testing press P ("toggle_package") to
## get or drop the package in any scene. Later, a pickup/delivery can
## just set PackageState.has_package.

signal changed(has_package: bool)

var has_package: bool = false:
	set(value):
		if value == has_package:
			return
		has_package = value
		changed.emit(value)

## Test helper: P toggles the package. Remove once real pickups exist.
@export var test_toggle_enabled: bool = true

func _ready() -> void:
	if not InputMap.has_action(&"toggle_package"):
		InputMap.add_action(&"toggle_package")
		var ev := InputEventKey.new()
		ev.physical_keycode = KEY_P
		InputMap.action_add_event(&"toggle_package", ev)

func _unhandled_input(event: InputEvent) -> void:
	if test_toggle_enabled and event.is_action_pressed(&"toggle_package"):
		has_package = not has_package
