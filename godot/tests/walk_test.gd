extends Node
## Regression test: walk through every door like a player (holding keys) and check that you
## arrive in the right room and stay there. Catches bugs a teleporting test can't, like B1:
## coming back from a side room bounced you straight through the hub.
##
## Run (headless, from the repo):
##   MAZE_WALKTEST_FIXTURE=<run.json> MAZE_PORT=1 godot --headless --path godot res://tests/walk_test.tscn
## The pytest wrapper (tests/test_godot_walk.py) writes the fixture and runs this for you.

const MOVES := ["move_left", "move_right", "move_up", "move_down"]
const OPPOSITE := {"N": "S", "S": "N", "E": "W", "W": "E"}
const STAY_SECONDS := 1.2

var world: World
var failures: Array[String] = []


func _ready() -> void:
	GameInput.setup()
	var path := OS.get_environment("MAZE_WALKTEST_FIXTURE")
	var data = JSON.parse_string(FileAccess.get_file_as_string(path)) if path != "" else null
	if typeof(data) != TYPE_DICTIONARY:
		print("WALKTEST FAIL: no fixture at '%s'" % path)
		get_tree().quit(2)
		return
	Brain.health["story_mode"] = bool(data.get("_story_mode", false))
	world = World.new()
	add_child(world)
	world.begin(data)
	await _settle()
	await _run()
	if failures.is_empty():
		print("WALKTEST PASS")
		get_tree().quit(0)
	else:
		for f in failures:
			print("WALKTEST FAIL: " + f)
		get_tree().quit(1)


func _run() -> void:
	var hub: Dictionary = world.rooms["r0"]
	# 1. Both side rooms and back, staying put each time (the B1 bug).
	for d in ["W", "E"]:
		if not hub["exits"].has(d):
			continue
		var side: String = hub["exits"][d]["to"]
		await _walk(d, side)
		await _walk(OPPOSITE[d], "r0")
	# 2. The locked north door must hold.
	await _walk("N", "r0", true)
	# 3. Once unlocked, north and back again.
	world.rooms["r0"]["exits"]["N"]["locked"] = false
	await world.debug_goto("r0")
	await _settle()
	await _walk("N", String(hub["exits"]["N"]["to"]))
	await _walk("S", "r0")


## Wait until no transition is running, then a little longer.
func _settle() -> void:
	var t := 0.0
	while world._transitioning and t < 10.0:
		await get_tree().process_frame
		t += get_process_delta_time()
	await get_tree().create_timer(0.3).timeout


func _press_toward(target: Vector2) -> void:
	var d := target - world.player.position
	for a in MOVES:
		Input.action_release(a)
	if d.x < -2:
		Input.action_press("move_left")
	elif d.x > 2:
		Input.action_press("move_right")
	if d.y < -2:
		Input.action_press("move_up")
	elif d.y > 2:
		Input.action_press("move_down")


## Walk out through a door; expect to end up (and stay) in `expect`.
func _walk(dir: String, expect: String, blocked: bool = false) -> void:
	var start := world.room_id
	var tiles: Array = world._door_tiles(dir)
	var door := Vector2.ZERO
	for c in tiles:
		door += world._cell_pos(c)
	door /= tiles.size()
	var outward := {"N": Vector2(0, -1), "S": Vector2(0, 1), "W": Vector2(-1, 0), "E": Vector2(1, 0)}
	var step: Vector2 = outward[dir]
	var approach: Vector2 = door - step * 30.0
	var t := 0.0
	var lined_up := false
	while t < (3.0 if blocked else 8.0):
		await get_tree().physics_frame
		t += get_physics_process_delta_time()
		if world.room_id != start:
			break
		if not lined_up:
			_press_toward(approach)
			lined_up = world.player.position.distance_to(approach) < 3.0
		else:
			_press_toward(door + step * 40.0)
	for a in MOVES:
		Input.action_release(a)
	await _settle()
	await get_tree().create_timer(STAY_SECONDS).timeout
	var label := "%s from %s" % [dir, start]
	if world.room_id != expect:
		failures.append("%s: expected to be in %s, ended in %s" % [label, expect, world.room_id])
	else:
		print("ok   %s -> %s" % [label, world.room_id])
