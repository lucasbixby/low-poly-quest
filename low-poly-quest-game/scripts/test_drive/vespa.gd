class_name Vespa
extends CharacterBody3D

## Rideable Vespa for the driving test scene (scenes/test_drive/).
##
## Arcade scooter physics on a CharacterBody3D: an engine RPM that
## ramps up while you hold the throttle, a road speed that follows the
## RPM up to max_speed, bicycle-style steering, lean into turns, and
## ramps you can launch off.
##
## Engine pulse ("driving animation"): the body and the rider shake
## with a thumping beat whose rate and strength follow the RPM. At
## idle it's a slow, soft putt-putt; at full revs it's a fast, harder
## buzz, a bit stronger while you're on the throttle. The rider rides
## the same beat a little later and a bit bigger (they sit on the
## seat's springs), leans back when accelerating and forward when
## braking, and the ride_sit clip plays faster with the revs.
##
## Model: vespa.glb faces +Z (front wheel at +Z) with its origin on
## the floor under the seat, at 2.5x scale like the chimp.
## Vespa_Body > Vespa_WheelRear (spins on local X),
## Vespa_Body > Vespa_Steering (turns about its own raked up axis)
## > Vespa_WheelFront (spins on local X).
##
## Controls while riding: W throttle, S brake (then reverse slowly),
## A/D steer, hold Space to lock the back wheel and skid to a stop,
## mouse looks around (the camera swings back behind you).
##
## Skid brake: the rear wheel stops turning, the drive is cut, the bike
## scrubs off speed, its back end slides out (to the outside of the
## turn if you're steering), it leaves a black tyre streak and the tyre
## squeals. All the numbers are in the "Skid brake" exports, so other
## bikes built on this class (bicycle, chopper...) can tune their own.
## Mounting/dismounting is done by the scene (see vespa_test.gd).
##
## The same script drives the other ride-on vehicles (scenes/test_drive/
## bicycle.tscn and chopper.tscn): parts_prefix picks the model's part
## names, ride_animation the rider's clip, and pedal_powered turns the
## engine into legs (no engine sound or shake; the crank turns with the
## rear wheel while you pedal and the rider's ride_pedal clip is locked
## to it, so the feet stay on the pedals). Each scene sets its own speed.

signal engine_started
signal engine_stopped

@export_group("Model")
## Name prefix of the model's parts: <prefix>_Steering, _WheelFront,
## _WheelRear (and for the bicycle _Crank, _PedalL/R, _TrainerL/R).
@export var parts_prefix: String = "Vespa"
## Wheel radius in the model (Blender units, before the 2.5x scale).
@export var wheel_radius: float = 0.17
## Training-wheel radius in the model (bicycle only).
@export var trainer_radius: float = 0.07
## Rider's clip while riding.
@export var ride_animation: StringName = &"ride_sit"
## Pedals instead of an engine (the bicycle): no engine sound or engine
## shake, the crank turns while you hold W and the ride clip follows it.
@export var pedal_powered: bool = false
## Rear-wheel turns per crank turn (bicycle gearing).
@export var gear_ratio: float = 2.0

@export_group("Engine")
## RPM with the engine running and no throttle.
@export var idle_rpm: float = 1600.0
## RPM at full throttle once it has ramped all the way up.
@export var max_rpm: float = 8500.0
## How fast the RPM climbs (RPM per second) with full throttle at low
## revs. It climbs slower as it nears max_rpm (see rpm_top_ease).
@export var rpm_rise_rate: float = 2800.0
## Fraction of rpm_rise_rate left right at the top, so the last bit
## of speed takes longer to reach (0.2 = 20%).
@export_range(0.05, 1.0) var rpm_top_ease: float = 0.25
## How fast the RPM drops (RPM per second) when you let off.
@export var rpm_fall_rate: float = 4000.0
## Little flutter at the rev limiter, in RPM.
@export var limiter_flutter: float = 180.0

@export_group("Speed")
## Top speed in m/s at max_rpm (22 m/s = ~79 km/h).
@export var max_speed: float = 22.0
## How fast the road speed catches up with the RPM (m/s per second).
@export var acceleration: float = 9.0
## Slowdown while coasting with no throttle (m/s per second).
@export var coast_drag: float = 3.0
## Slowdown while holding the brake (m/s per second).
@export var brake_deceleration: float = 20.0
## Holding brake while stopped backs up at this speed (m/s).
@export var reverse_speed: float = 3.0
@export var gravity: float = 24.0

@export_group("Steering")
## Distance between the wheel contact points (m, at 2.5x scale).
@export var wheelbase: float = 2.1
## Handlebar angle at walking pace and at top speed (degrees).
@export var max_steer_deg: float = 32.0
@export var high_speed_steer_deg: float = 8.0
## How fast the handlebar follows input.
@export var steer_speed: float = 5.0
## How much of the steering still works in the air (0..1).
@export var air_steer: float = 0.3
## Most the bike leans into a turn (degrees), and how quickly.
@export var max_lean_deg: float = 30.0
@export var lean_speed: float = 6.0
## How quickly the bike pitches to match ramps and its flight path.
@export var pitch_speed: float = 12.0
## Where the wheels touch the ground along the bike (m from the
## origin under the seat, at 2.5x scale). Used to sit the bike flat on
## slopes: the ground is checked under each wheel.
@export var rear_wheel_z: float = -0.65
@export var front_wheel_z: float = 1.5
## Ground further than this below the bike under a wheel counts as a
## drop (ramp edge), not a slope.
@export var wheel_max_drop: float = 1.0
@export_flags_3d_physics var ground_mask: int = 1

@export_group("Skid brake")
## Turn the Space skid brake on or off for this bike.
@export var skid_enabled: bool = true
## Slowdown while skidding (m/s per second). A bit gentler than the S
## brake, since a locked back wheel grips less.
@export var skid_deceleration: float = 13.0
## How far the back end slides out at speed (degrees), and the speed
## (m/s) where it slides the full amount.
@export var skid_slide_deg: float = 14.0
@export var skid_full_slide_speed: float = 14.0
## Side-to-side wiggle of the back end while sliding (degrees, per second).
@export var skid_wobble_deg: float = 3.0
@export var skid_wobble_hz: float = 2.2
## How quickly the slide kicks in and straightens back out.
@export var skid_response: float = 7.0
## Tyre streak on the ground: width (m), how long a mark stays before
## the oldest is reused, and how dark it is.
@export var skid_marks: bool = true
@export var skid_mark_width: float = 0.2
@export var skid_mark_max: int = 240
@export var skid_mark_color: Color = Color(0.04, 0.04, 0.04, 0.6)
## Tyre squeal loudness (0..1 of the engine sound) at full slide.
@export var skid_squeal: float = 0.45

@export_group("Engine pulse")
## Beats per second of the body shake at idle and at max_rpm.
@export var pulse_hz_idle: float = 4.0
@export var pulse_hz_max: float = 15.0
## Up-down shake of the body (m) at idle and at max_rpm.
@export var pulse_bob_idle: float = 0.02
@export var pulse_bob_max: float = 0.04
## Rocking of the body (degrees) at idle and at max_rpm.
@export var pulse_rock_idle_deg: float = 0.5
@export var pulse_rock_max_deg: float = 1.4
## Extra shake while on the throttle (0.6 = 60% stronger at full).
@export var pulse_throttle_boost: float = 0.6
## The rider follows the body's beat this much later (radians of the
## beat) and this many times bigger.
@export var rider_pulse_lag: float = 0.9
@export var rider_pulse_scale: float = 1.6
## Rider leans back when speeding up and forward when braking (degrees
## at full acceleration/braking).
@export var rider_accel_lean_deg: float = 6.0
## ride_sit playback speed at idle and at max_rpm.
@export var rider_anim_speed_idle: float = 0.7
@export var rider_anim_speed_max: float = 1.8

@export_group("Camera")
@export var camera_distance: float = 8.0
## Extra camera distance at top speed.
@export var camera_speed_pullback: float = 2.5
@export var camera_height: float = 2.6
@export var camera_pitch_deg: float = -14.0
@export var camera_fov: float = 70.0
@export var camera_fov_at_speed: float = 82.0
@export var camera_follow: float = 6.0
@export var mouse_sensitivity: float = 0.003
## Camera collision: rays from just above the bike to the camera; if a
## house wall (layer 2) or the ground (layer 1) is in the way, the
## camera is pulled in in front of it right away, and slides back out
## once it's clear.
@export_flags_3d_physics var camera_collision_mask: int = 3
@export var camera_radius: float = 0.4
## How fast (0..1 of the full distance per second) it slides back out.
@export var camera_return_rate: float = 1.5

@export_group("Overhead camera")
## Street scene only: riding fast down the street (along the roll axis)
## eases the camera up into a high view looking down the road ahead.
## Crossing the street, slowing down, or riding on the sidewalk eases
## it back to the normal chase camera.
@export var overhead_enabled: bool = true
## Speed (m/s) to go up, and the lower speed that brings it back down
## (the gap stops it bobbing when you hover around one speed).
@export var overhead_enter_speed: float = 12.0
@export var overhead_exit_speed: float = 8.0
## How far off straight down the street you can point and stay up
## (degrees). Steering further across the street brings it back down.
@export var overhead_max_angle_deg: float = 30.0
## Seconds to blend up, and back down.
@export var overhead_rise_time: float = 2.0
@export var overhead_fall_time: float = 0.9
## The overhead camera: pivot height above the bike, pitch, distance
## back from the pivot, and field of view. The defaults put it about
## 15 m above the bike for everyday riding; for a wider "see the
## traffic coming" view (e.g. a driving challenge) about 28 / -70 / 12
## puts it roughly 39 m up.
@export var overhead_height: float = 9.0
@export var overhead_pitch_deg: float = -58.0
@export var overhead_distance: float = 7.0
@export var overhead_fov: float = 75.0
## Ground this much higher than the track's road radius counts as the
## sidewalk (road is 40 m from the axis, sidewalks 40.9 m).
@export var sidewalk_rise: float = 0.4

@export_group("Engine sound")
@export var engine_sound: bool = true
@export var engine_volume_db: float = -8.0
## Two-cylinder "lub-dub" beat (the chopper) instead of the scooter's
## single-cylinder putt.
@export var v_twin: bool = false

@onready var _tilt: Node3D = $Tilt
@onready var _model: Node3D = $Tilt/Model
@onready var _rider: Node3D = $Tilt/Rider
@onready var _camera_rig: Node3D = $CameraRig
@onready var _camera: Camera3D = $CameraRig/Camera3D
@onready var _audio: AudioStreamPlayer3D = $EngineAudio

var _steering: Node3D
var _wheel_front: Node3D
var _wheel_rear: Node3D
var _crank: Node3D
var _pedals: Array[Node3D] = []
var _trainers: Array[Node3D] = []
var _crank_angle: float = 0.0
var _trainer_angle: float = 0.0
var _cadence: float = 0.0
var _steering_rest: Basis
var _rider_anim: AnimationPlayer
var _rider_package: PackageCarrier
var _rider_rest: Transform3D
var _model_rest: Transform3D

## Set to the street's CylinderTrack to ride in the rolling street
## scene instead of moving the bike itself (see vespa_spawner.gd).
var track: CylinderTrack
var _parked: bool = false
var _ridden: bool = false
var _air_time: float = 0.0
var _engine_on: bool = false
var _rpm: float = 0.0
var _speed: float = 0.0
var _throttle: float = 0.0
var _steer: float = 0.0
var _lean: float = 0.0
var _pitch: float = 0.0
var _lift: float = 0.0
var _pulse_phase: float = 0.0
var _accel_lean: float = 0.0
var _last_speed: float = 0.0
var _wheel_angle: float = 0.0
var _cam_yaw_offset: float = 0.0
var _cam_pitch_offset: float = 0.0
## 0 = normal chase camera, 1 = overhead street view (eased).
var _overhead: float = 0.0
var _overhead_on: bool = false
var _cam_base: Vector3
## 0..1 of the wanted camera distance that's clear of walls (eased).
var _cam_clear: float = 1.0
var _on_sidewalk: bool = false

## Self-driving for the title screen: while >= 0 the ridden bike holds
## this speed (m/s) dead straight and ignores the controls.
var _autopilot_speed: float = -1.0
var _audio_playback: AudioStreamGeneratorPlayback
var _audio_phase: float = 0.0
var _audio_rate: float = 22050.0

## Skid brake state.
var _skid_held: bool = false
## 0..1 how hard the back wheel is sliding right now (eased).
var _skid: float = 0.0
var _skid_yaw: float = 0.0
var _skid_side: float = 1.0
var _skid_time: float = 0.0
var _rear_wheel_angle: float = 0.0
var _skid_mark_mat: StandardMaterial3D
var _skid_mark_mesh: PlaneMesh
var _skid_mark_nodes: Array[MeshInstance3D] = []
var _skid_mark_parent: Node3D
## Last streak point, in _skid_mark_parent's local space (so it rolls
## along with the street's CylinderTrack).
var _skid_mark_last: Vector3
var _skid_mark_has_last: bool = false
var _squeal_phase: float = 0.0

func _ready() -> void:
	_steering = _part("Steering")
	_wheel_front = _part("WheelFront")
	_wheel_rear = _part("WheelRear")
	_crank = _part("Crank")
	for n in ["PedalL", "PedalR"]:
		var p := _part(n)
		if p:
			_pedals.append(p)
	for n in ["TrainerL", "TrainerR"]:
		var t := _part(n)
		if t:
			_trainers.append(t)
	if _steering:
		_steering_rest = _steering.transform.basis
	_rider_anim = _rider.find_child("AnimationPlayer", true, false) as AnimationPlayer
	_rider_rest = _rider.transform
	_model_rest = _model.transform
	_rider.visible = false
	# The duffle bag on the rider's back while carrying a package.
	_rider_package = PackageCarrier.new()
	_rider_package.name = "PackageCarrier"
	_rider.add_child(_rider_package)
	_camera_rig.top_level = true
	_camera.current = false
	_snap_camera()

## Starts riding: shows the rider, turns on the engine and the camera.
func mount() -> void:
	_ridden = true
	_rider.visible = true
	if _rider_anim and _rider_anim.has_animation(ride_animation):
		_rider_anim.play(ride_animation)
		if pedal_powered:
			_rider_anim.speed_scale = 0.0     # seeked to the crank instead
	_cam_yaw_offset = 0.0
	_cam_pitch_offset = 0.0
	_overhead = 0.0
	_overhead_on = false
	_snap_camera()
	_camera.current = true
	start_engine()

## Stops riding. The engine keeps idling until stop_engine().
func dismount() -> void:
	_ridden = false
	_rider.visible = false
	_throttle = 0.0
	_camera.current = false

func is_ridden() -> bool:
	return _ridden

func start_engine() -> void:
	if _engine_on:
		return
	_engine_on = true
	_rpm = idle_rpm
	if engine_sound and not pedal_powered and _audio:
		var gen := AudioStreamGenerator.new()
		gen.mix_rate = _audio_rate
		gen.buffer_length = 0.15
		_audio.stream = gen
		_audio.volume_db = engine_volume_db
		_audio.play()
		_audio_playback = _audio.get_stream_playback() as AudioStreamGeneratorPlayback
	engine_started.emit()

func stop_engine() -> void:
	if not _engine_on:
		return
	_engine_on = false
	_rpm = 0.0
	if _audio:
		_audio.stop()
	_audio_playback = null
	engine_stopped.emit()

## Parked bikes in the street scene ride along on the track and skip
## their own physics.
func set_parked(parked: bool) -> void:
	_parked = parked
	for c in get_children():
		if c is CollisionShape3D:
			c.disabled = parked
	if parked:
		reset_motion()
		_lean = 0.0
		_pitch = 0.0
		_lift = 0.0
		_tilt.transform = Transform3D.IDENTITY

## Stops the bike dead (used when respawning it).
func reset_motion() -> void:
	_speed = 0.0
	_last_speed = 0.0
	velocity = Vector3.ZERO
	if _engine_on:
		_rpm = idle_rpm

## On the ground, ignoring single-frame blips off it.
func is_grounded() -> bool:
	return _air_time < 0.15

func get_rpm() -> float:
	return _rpm

## Forward speed in m/s (negative when reversing).
func get_speed() -> float:
	return _speed

func get_throttle() -> float:
	return _throttle

## Pedalling cadence in crank turns per minute (bicycle).
func get_cadence() -> float:
	return _cadence

## Makes the bike drive itself straight ahead at `speed` m/s, ignoring
## the controls (title screen). Pass a negative speed to hand the
## controls back. With snap, it's at that speed right away.
func set_autopilot(speed: float, snap: bool = false) -> void:
	_autopilot_speed = speed
	if speed >= 0.0 and snap:
		_speed = speed
		_last_speed = speed
		_steer = 0.0
		if _engine_on:
			_rpm = _cruise_rpm(speed)

func is_on_autopilot() -> bool:
	return _autopilot_speed >= 0.0

## The camera that follows the bike while it's ridden.
func get_chase_camera() -> Camera3D:
	return _camera

func _cruise_rpm(speed: float) -> float:
	return idle_rpm + (max_rpm - idle_rpm) * clampf(speed / maxf(max_speed, 0.01), 0.0, 1.0)

## RPM as 0 (idle) .. 1 (max_rpm).
func get_rpm_fraction() -> float:
	return clampf((_rpm - idle_rpm) / maxf(max_rpm - idle_rpm, 1.0), 0.0, 1.0)

## True while the rider is holding the skid brake.
func is_skid_braking() -> bool:
	return _skid_held

## 0..1 how hard the back wheel is sliding (0 when stopped or not skidding).
func get_skid_amount() -> float:
	return _skid * clampf(absf(_speed) / 3.0, 0.0, 1.0)

func _unhandled_input(event: InputEvent) -> void:
	if not _ridden:
		return
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		_cam_yaw_offset -= event.relative.x * mouse_sensitivity
		_cam_pitch_offset = clampf(_cam_pitch_offset - event.relative.y * mouse_sensitivity,
			deg_to_rad(-50.0), deg_to_rad(30.0))

func _physics_process(delta: float) -> void:
	if _parked:
		return
	var skid_in := false
	var throttle_in := 0.0
	var brake_in := 0.0
	var steer_in := 0.0
	if _ridden and _autopilot_speed < 0.0:
		throttle_in = Input.get_action_strength("forward")
		brake_in = Input.get_action_strength("backward")
		steer_in = Input.get_axis("right", "left")
		skid_in = skid_enabled and Input.is_action_pressed("brake")
		if skid_in:
			# A locked back wheel cuts the drive: no throttle, no reverse.
			throttle_in = 0.0
			brake_in = 0.0
	_update_engine(throttle_in, brake_in, delta)
	_update_skid(skid_in, delta)
	_update_steering(steer_in, delta)
	if track and _ridden:
		_move_on_track(delta)
	else:
		_move(delta)
	_update_lean_and_pitch(delta)

func _process(delta: float) -> void:
	_update_wheels(delta)
	_update_pulse(delta)
	_update_camera(delta)
	_fill_engine_audio()
	if _rider_package:
		_rider_package.set_mode(PackageCarrier.Mode.BACK if _ridden and PackageState.has_package
			else PackageCarrier.Mode.NONE)

func _update_engine(throttle_in: float, brake_in: float, delta: float) -> void:
	_throttle = move_toward(_throttle, throttle_in if _engine_on else 0.0, 6.0 * delta)
	var range_rpm := maxf(max_rpm - idle_rpm, 1.0)

	if _autopilot_speed >= 0.0 and _engine_on:
		# Steady cruise: a bit of throttle, revs matching the road speed.
		_throttle = move_toward(_throttle, 0.5, 6.0 * delta)
		_speed = move_toward(_speed, _autopilot_speed, acceleration * delta)
		_rpm = move_toward(_rpm, _cruise_rpm(_speed), rpm_rise_rate * delta)
		return

	if _engine_on and _throttle > 0.01 and _speed >= -0.1:
		# Revs climb, quickly at first and slower near the top.
		var room := 1.0 - get_rpm_fraction()
		var rate := rpm_rise_rate * lerpf(rpm_top_ease, 1.0, room) * _throttle
		_rpm = move_toward(_rpm, max_rpm, rate * delta)
		# Road speed follows the revs (a scooter's automatic gearbox).
		var target := max_speed * get_rpm_fraction()
		if _speed < target:
			_speed = move_toward(_speed, target, acceleration * delta)
		else:
			_speed = move_toward(_speed, target, coast_drag * delta)
	else:
		if brake_in > 0.01 and _speed > 0.1:
			_speed = move_toward(_speed, 0.0, brake_deceleration * brake_in * delta)
		elif brake_in > 0.01 and _engine_on:
			_speed = move_toward(_speed, -reverse_speed * brake_in, acceleration * 0.5 * delta)
		else:
			_speed = move_toward(_speed, 0.0, coast_drag * delta)
		# Off the throttle the revs drop back toward what the road
		# speed turns the engine at (or idle).
		var coast_rpm := idle_rpm + range_rpm * clampf(absf(_speed) / maxf(max_speed, 0.01), 0.0, 1.0) * 0.85
		if _engine_on:
			_rpm = move_toward(_rpm, coast_rpm, rpm_fall_rate * delta)

	if _engine_on and _rpm >= max_rpm - 1.0 and _throttle > 0.9:
		_rpm = max_rpm - randf() * limiter_flutter

## Space skid brake: scrubs off speed with the back wheel locked, slides
## the back end out and lays down a tyre streak.
func _update_skid(skid_in: bool, delta: float) -> void:
	if skid_in and not _skid_held:
		# Pick which way the back end kicks out when riding straight.
		_skid_side = 1.0 if randf() < 0.5 else -1.0
		_skid_time = 0.0
	_skid_held = skid_in
	var moving := absf(_speed) > 0.3
	if skid_in and is_grounded():
		_speed = move_toward(_speed, 0.0, skid_deceleration * delta)
	var sliding := skid_in and is_grounded() and moving
	_skid = move_toward(_skid, 1.0 if sliding else 0.0, skid_response * delta)

	# Back end slides out: to the outside of the turn when steering,
	# otherwise to a random side, with a wiggle. Less as it slows.
	_skid_time += delta
	var side := signf(_steer) if absf(_steer) > 0.02 else _skid_side
	var speed_frac := clampf(absf(_speed) / maxf(skid_full_slide_speed, 0.01), 0.0, 1.0)
	var steer_frac := clampf(absf(_steer) / deg_to_rad(maxf(max_steer_deg, 1.0)), 0.0, 1.0)
	var yaw_target := deg_to_rad(skid_slide_deg) * side * lerpf(0.5, 1.0, steer_frac) * speed_frac * signf(_speed)
	yaw_target += deg_to_rad(skid_wobble_deg) * sin(TAU * skid_wobble_hz * _skid_time) * speed_frac
	yaw_target *= _skid
	_skid_yaw = lerpf(_skid_yaw, yaw_target, 1.0 - exp(-skid_response * delta))

	if skid_marks and _skid > 0.5 and moving:
		_lay_skid_mark()
	else:
		_skid_mark_has_last = false

## Adds the next piece of tyre streak under the back wheel, joined to
## the last one.
func _lay_skid_mark() -> void:
	if _skid_mark_parent == null or not is_instance_valid(_skid_mark_parent):
		_skid_mark_parent = track if track else get_parent() as Node3D
		if _skid_mark_parent == null:
			return
	var contact := _tilt.global_transform * Vector3(0.0, 0.0, rear_wheel_z)
	var query := PhysicsRayQueryParameters3D.create(
		contact + Vector3.UP * 1.0, contact + Vector3.DOWN * 1.5, ground_mask, [get_rid()])
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	if hit.is_empty():
		_skid_mark_has_last = false
		return
	var normal: Vector3 = hit.normal
	var point: Vector3 = hit.position + normal * 0.015
	var local := _skid_mark_parent.to_local(point)
	if not _skid_mark_has_last:
		_skid_mark_last = local
		_skid_mark_has_last = true
		return
	var from := _skid_mark_parent.to_global(_skid_mark_last)
	var length := from.distance_to(point)
	if length < 0.25:
		return
	if length > 3.0:
		# Jumped (respawn, teleport): start a fresh streak.
		_skid_mark_last = local
		return
	if _skid_mark_mat == null:
		_skid_mark_mat = StandardMaterial3D.new()
		_skid_mark_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_skid_mark_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_skid_mark_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		_skid_mark_mat.albedo_color = skid_mark_color
		_skid_mark_mesh = PlaneMesh.new()
		_skid_mark_mesh.size = Vector2(skid_mark_width, 1.0)
		_skid_mark_mesh.material = _skid_mark_mat
	var mark: MeshInstance3D
	if _skid_mark_nodes.size() >= skid_mark_max:
		mark = _skid_mark_nodes.pop_front()
		if not is_instance_valid(mark):
			mark = null
	if mark == null:
		mark = MeshInstance3D.new()
		mark.name = "SkidMark"
		mark.mesh = _skid_mark_mesh
		mark.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	if mark.get_parent() != _skid_mark_parent:
		if mark.get_parent():
			mark.get_parent().remove_child(mark)
		_skid_mark_parent.add_child(mark)
	_skid_mark_nodes.append(mark)
	# Lay a strip from the last point to this one (a bit longer, so the
	# pieces overlap without gaps).
	var z := (point - from) / length
	var x := normal.cross(z).normalized()
	var y := z.cross(x)
	mark.global_transform = Transform3D(Basis(x, y, z * (length + 0.05)), (from + point) * 0.5)
	_skid_mark_last = local

func _update_steering(steer_in: float, delta: float) -> void:
	var speed_frac := clampf(absf(_speed) / maxf(max_speed, 0.01), 0.0, 1.0)
	var limit := deg_to_rad(lerpf(max_steer_deg, high_speed_steer_deg, speed_frac))
	_steer = move_toward(_steer, steer_in * limit, steer_speed * delta)

## Street-scene riding: the bike stays put and rolls/shifts the
## CylinderTrack under it, the same way the walking player does.
func _move_on_track(delta: float) -> void:
	rotate_y(_speed * tan(_steer) / wheelbase * delta)
	var forward := global_basis.z
	forward.y = 0.0
	var step := forward.normalized() * _speed * delta
	var radius := -1.0
	var query := PhysicsRayQueryParameters3D.create(
		global_position + Vector3.UP * 3.0, global_position + Vector3.DOWN * 6.0, ground_mask, [get_rid()])
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	if not hit.is_empty():
		var center := track.global_position
		radius = Vector2(hit.position.y - center.y, hit.position.z - center.z).length()
		global_position.y = hit.position.y
		_on_sidewalk = radius > track.default_radius + sidewalk_rise
	track.roll_distance(step.z, radius)
	var moved: float = track.shift_distance(step.x)
	# Sideways limit (house fronts) reached: scrub off the blocked part.
	if absf(step.x) > 0.0001 and absf(moved) < absf(step.x) * 0.5:
		_speed *= 1.0 - minf(4.0 * delta, 1.0) * absf(forward.normalized().x)
	velocity = Vector3.ZERO
	_air_time = 0.0

func _move(delta: float) -> void:
	var yaw_rate := _speed * tan(_steer) / wheelbase
	if not is_grounded():
		yaw_rate *= air_steer
	rotate_y(yaw_rate * delta)

	var forward := global_basis.z
	forward.y = 0.0
	forward = forward.normalized()

	if is_on_floor():
		# Drive along the ground, so going up a ramp sends you upward
		# and you fly off the top.
		var n := get_floor_normal()
		var along := (forward - n * forward.dot(n)).normalized()
		velocity = along * _speed
	else:
		var vy := velocity.y - gravity * delta
		velocity = forward * _speed
		velocity.y = vy

	move_and_slide()
	_air_time = 0.0 if is_on_floor() else _air_time + delta

	# Hitting a wall eats the speed going into it.
	if is_on_wall():
		var real := get_real_velocity()
		real.y = 0.0
		var kept := real.dot(forward)
		if absf(kept) < absf(_speed):
			_speed = kept

func _update_lean_and_pitch(delta: float) -> void:
	# Lean into turns: angle whose tangent is sideways g over gravity.
	var yaw_rate := _speed * tan(_steer) / wheelbase
	var lean_target := 0.0
	if is_grounded():
		lean_target = atan(-yaw_rate * absf(_speed) / gravity)
	var max_lean := deg_to_rad(max_lean_deg)
	lean_target = clampf(lean_target, -max_lean, max_lean)
	_lean = lerpf(_lean, lean_target, 1.0 - exp(-lean_speed * delta))

	# Pitch: on the ground, sit both wheels on whatever is under them
	# (so the bike tips smoothly onto and off ramps); in the air,
	# follow the flight arc.
	var pitch_target := 0.0
	var lift_target := 0.0
	if is_grounded():
		var rear := _ground_under(rear_wheel_z)
		var front := _ground_under(front_wheel_z)
		var here := global_position.y
		# A wheel hanging over a drop (ramp top, ledge) just stays level.
		if is_nan(rear) or rear < here - wheel_max_drop:
			rear = here
		if is_nan(front) or front < here - wheel_max_drop:
			front = here
		var rise := atan2(front - rear, front_wheel_z - rear_wheel_z)
		pitch_target = -rise
		# Raise/lower the body so the rear wheel touches its ground
		# once tipped (rotation is about the origin under the seat).
		lift_target = clampf(rear - here - rear_wheel_z * sin(rise), -0.6, 0.6)
	else:
		var horizontal := Vector2(velocity.x, velocity.z).length()
		if horizontal > 1.0:
			pitch_target = -atan2(velocity.y, horizontal) * signf(_speed) * 0.6
	var k := 1.0 - exp(-pitch_speed * delta)
	_pitch = lerpf(_pitch, pitch_target, k)
	_lift = lerpf(_lift, lift_target, k)
	# The skid slide swings the back end out around the front wheel.
	_tilt.rotation = Vector3(_pitch, _skid_yaw, _lean)
	var pivot := Vector3(0.0, 0.0, front_wheel_z)
	_tilt.position = Vector3(0.0, _lift, 0.0) + pivot - Basis(Vector3.UP, _skid_yaw) * pivot

	# Rider's lean from acceleration (smoothed).
	var accel := (_speed - _last_speed) / maxf(delta, 0.0001)
	_last_speed = _speed
	_accel_lean = lerpf(_accel_lean, clampf(accel / acceleration, -1.5, 1.0), 1.0 - exp(-5.0 * delta))

## Height of the ground under a point this far along the bike's
## forward axis (NAN if nothing is there).
func _ground_under(local_z: float) -> float:
	var forward := global_basis.z
	forward.y = 0.0
	var p := global_position + forward.normalized() * local_z
	var query := PhysicsRayQueryParameters3D.create(
		p + Vector3.UP * 1.5, p + Vector3.DOWN * (wheel_max_drop + 0.5), ground_mask, [get_rid()])
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	return NAN if hit.is_empty() else hit.position.y

func _update_wheels(delta: float) -> void:
	# Wheel radius in the model times the model's scale (2.5x).
	var radius := wheel_radius * _model.scale.y
	var turn := _speed / radius * delta
	_wheel_angle = fposmod(_wheel_angle + turn, TAU)
	# The back wheel stays locked while the skid brake is held.
	if not _skid_held:
		_rear_wheel_angle = fposmod(_rear_wheel_angle + turn, TAU)
	if not _trainers.is_empty():
		_trainer_angle = fposmod(_trainer_angle + turn * wheel_radius / trainer_radius, TAU)
		for t in _trainers:
			t.rotation.x = _trainer_angle
	if _crank:
		# Pedalling turns the crank with the rear wheel; off the pedals
		# the wheel freewheels and the cranks stay where they are.
		var crank_turn := 0.0
		if _ridden and _throttle > 0.05 and _speed > -0.1:
			crank_turn = maxf(turn, 1.5 * delta * _throttle) / gear_ratio
		_crank_angle = fposmod(_crank_angle + crank_turn, TAU)
		_cadence = lerpf(_cadence, crank_turn / maxf(delta, 0.0001) * 60.0 / TAU, 1.0 - exp(-4.0 * delta))
		_crank.rotation.x = _crank_angle
		for p in _pedals:
			p.rotation.x = -_crank_angle      # pedals stay level
		if _rider_anim and _ridden and _rider_anim.current_animation == ride_animation:
			_rider_anim.seek(_crank_angle / TAU * _rider_anim.current_animation_length, true)
	if _wheel_rear:
		_wheel_rear.rotation.x = _rear_wheel_angle
	if _wheel_front:
		_wheel_front.rotation.x = _wheel_angle
	if _steering:
		_steering.transform.basis = _steering_rest * Basis(Vector3.UP, _steer)

## The engine "animation": a thumping beat on the body and rider
## whose speed and strength follow the RPM.
func _update_pulse(delta: float) -> void:
	if pedal_powered:
		# No engine: the rider just leans with the speeding up/slowing down.
		_model.transform = _model_rest
		var r := _rider_rest
		r.basis = r.basis * Basis(Vector3.RIGHT, -deg_to_rad(rider_accel_lean_deg) * _accel_lean)
		_rider.transform = r
		return
	if not _engine_on:
		_model.transform = _model_rest
		_rider.transform = _rider_rest
		return
	var n := get_rpm_fraction()
	var hz := lerpf(pulse_hz_idle, pulse_hz_max, n)
	_pulse_phase = fposmod(_pulse_phase + TAU * hz * delta, TAU * 64.0)
	var strength := 1.0 + pulse_throttle_boost * _throttle
	var bob := lerpf(pulse_bob_idle, pulse_bob_max, n) * strength
	var rock := deg_to_rad(lerpf(pulse_rock_idle_deg, pulse_rock_max_deg, n)) * strength

	# A sharp kick on each beat rather than a smooth sine, like a
	# single-cylinder engine firing.
	var body_kick := _thump(_pulse_phase)
	var body := _model_rest
	body.origin.y += bob * body_kick
	body.basis = body.basis * Basis.from_euler(Vector3(
		rock * 0.5 * sin(_pulse_phase + 0.4),
		0.0,
		rock * sin(_pulse_phase * 0.5)))
	_model.transform = body

	var rider_kick := _thump(_pulse_phase - rider_pulse_lag)
	var rider := _rider_rest
	rider.origin.y += bob * rider_pulse_scale * rider_kick
	var lean_back := deg_to_rad(rider_accel_lean_deg) * _accel_lean
	rider.basis = rider.basis * Basis.from_euler(Vector3(
		-lean_back + rock * 0.6 * sin(_pulse_phase - rider_pulse_lag),
		0.0,
		rock * 0.7 * sin((_pulse_phase - rider_pulse_lag) * 0.5)))
	_rider.transform = rider
	if _rider_anim and _ridden:
		_rider_anim.speed_scale = lerpf(rider_anim_speed_idle, rider_anim_speed_max, n)

func _thump(phase: float) -> float:
	var s := 0.5 + 0.5 * sin(phase)
	return s * s * s - 0.15

func _update_camera(delta: float) -> void:
	if not _ridden:
		return
	var speed_frac := clampf(absf(_speed) / maxf(max_speed, 0.01), 0.0, 1.0)
	# Let the camera swing back behind the bike once you're moving.
	if absf(_speed) > 2.0:
		var back := 1.0 - exp(-1.5 * delta)
		_cam_yaw_offset = lerp_angle(_cam_yaw_offset, 0.0, back)
		_cam_pitch_offset = lerpf(_cam_pitch_offset, 0.0, back)
	var t := 1.0 - exp(-camera_follow * delta)
	var target_pos := global_position + Vector3.UP * camera_height
	_update_overhead(delta)
	var o := smoothstep(0.0, 1.0, _overhead)
	# The chase pivot follows the bike smoothly; the overhead lift goes
	# on top of it so the rise follows the eased blend without lag.
	_cam_base = _cam_base.lerp(target_pos, t)
	_camera_rig.global_position = _cam_base + Vector3.UP * (overhead_height - camera_height) * o
	var yaw := rotation.y + PI + _cam_yaw_offset
	var rig_rot := _camera_rig.rotation
	rig_rot.y = lerp_angle(rig_rot.y, yaw, t)
	rig_rot.x = deg_to_rad(lerpf(camera_pitch_deg, overhead_pitch_deg, o)) + _cam_pitch_offset
	rig_rot.z = 0.0
	_camera_rig.rotation = rig_rot
	var chase_distance := camera_distance + camera_speed_pullback * speed_frac
	_camera.position = Vector3(0.0, 0.0, lerpf(chase_distance, overhead_distance, o))
	_keep_camera_clear(delta)
	_camera.fov = lerpf(lerpf(camera_fov, camera_fov_at_speed, speed_frac), overhead_fov, o)

## Pulls the camera in along the line from just above the bike to where
## it wants to be, so it never ends up inside a house.
func _keep_camera_clear(delta: float) -> void:
	var anchor := global_position + Vector3.UP * camera_height
	var wanted := _camera.global_position
	var line := wanted - anchor
	var length := line.length()
	if length < 0.01:
		return
	var dir := line / length
	var side := dir.cross(Vector3.UP)
	if side.length_squared() < 0.0001:
		side = Vector3.RIGHT
	side = side.normalized()
	var up := side.cross(dir).normalized()
	var space := get_world_3d().direct_space_state
	var allowed := length
	# Center ray plus four offset by camera_radius, so the camera acts
	# like a small ball and can't slip through thin gaps.
	for offset in [Vector3.ZERO, side, -side, up, -up]:
		var start: Vector3 = anchor + offset * camera_radius
		var query := PhysicsRayQueryParameters3D.create(
			start, start + dir * (length + camera_radius), camera_collision_mask, [get_rid()])
		query.hit_back_faces = true
		var hit := space.intersect_ray(query)
		if not hit.is_empty():
			allowed = minf(allowed, start.distance_to(hit.position) - camera_radius)
	var frac := clampf(allowed / length, 0.0, 1.0)
	if frac < _cam_clear:
		_cam_clear = frac
	else:
		_cam_clear = move_toward(_cam_clear, frac, camera_return_rate * delta)
	if _cam_clear < 1.0:
		_camera.global_position = anchor + line * _cam_clear

## Decides whether the overhead street view should be on and eases
## _overhead toward it. Only in the rolling street (track set).
func _update_overhead(delta: float) -> void:
	if not overhead_enabled or track == null:
		_overhead_on = false
	else:
		var forward := global_basis.z
		forward.y = 0.0
		forward = forward.normalized()
		# The street runs along world Z (the track's roll direction).
		var along := absf(forward.z) >= cos(deg_to_rad(overhead_max_angle_deg))
		var fast := _speed >= (overhead_exit_speed if _overhead_on else overhead_enter_speed)
		_overhead_on = along and fast and not _on_sidewalk and is_grounded()
	var rate := 1.0 / maxf(overhead_rise_time if _overhead_on else overhead_fall_time, 0.01)
	_overhead = move_toward(_overhead, 1.0 if _overhead_on else 0.0, rate * delta)

## 0..1 how far the camera is into the overhead street view.
func get_overhead_blend() -> float:
	return _overhead

func _snap_camera() -> void:
	_cam_base = global_position + Vector3.UP * camera_height
	_camera_rig.global_position = _cam_base
	_camera_rig.rotation = Vector3(deg_to_rad(camera_pitch_deg), rotation.y + PI, 0.0)
	_camera.position = Vector3(0.0, 0.0, camera_distance)
	_cam_clear = 1.0

## Simple synthesized putt-putt: one firing per two crank turns.
func _fill_engine_audio() -> void:
	if _audio_playback == null:
		return
	var frames := _audio_playback.get_frames_available()
	if frames <= 0:
		return
	var fire_hz := _rpm / 120.0
	var volume := 0.35 + 0.4 * _throttle
	var squeal := skid_squeal * get_skid_amount()
	# The squeal's pitch drops a little as the bike slows.
	var squeal_hz := lerpf(700.0, 1150.0, clampf(absf(_speed) / maxf(skid_full_slide_speed, 0.01), 0.0, 1.0))
	for i in frames:
		_audio_phase += fire_hz / _audio_rate
		if _audio_phase > 1000.0:
			_audio_phase -= 1000.0
		var p := fposmod(_audio_phase, 1.0)
		var s: float
		if v_twin:
			# Two firings close together, then a gap: potato-potato.
			var c := fposmod(_audio_phase * 0.5, 1.0)
			var env := exp(-c * 9.0) + (exp(-(c - 0.375) * 9.0) * 0.8 if c >= 0.375 else 0.0)
			s = env * sin(TAU * c * 5.0) * 0.9 \
				+ 0.3 * sin(TAU * _audio_phase) \
				+ randf_range(-0.04, 0.04)
		else:
			s = exp(-p * 5.0) * sin(TAU * p * 3.0) * 0.8 \
				+ 0.25 * sin(TAU * _audio_phase * 2.0) \
				+ randf_range(-0.05, 0.05)
		s *= volume
		if squeal > 0.001:
			_squeal_phase = fposmod(_squeal_phase + squeal_hz / _audio_rate, 1.0)
			var q := sin(TAU * _squeal_phase) + 0.4 * sin(TAU * _squeal_phase * 2.03)
			s += squeal * (0.35 * q * randf_range(0.6, 1.0) + 0.25 * randf_range(-1.0, 1.0))
		_audio_playback.push_frame(Vector2(s, s))

func _part(part_name: String) -> Node3D:
	return _model.find_child(parts_prefix + "_" + part_name, true, false) as Node3D
