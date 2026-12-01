extends MazeScene
## 03:00 (Act III memory room). A clock counts down to the hour you're most often awake. When it
## gets there, the lights die, the candles go out, and the Shadow comes. Your memory is somewhere
## in the dark, in the far corner. Get it.

var _clock: Label
var _minutes := 3
var _dark := false


func begin() -> void:
	overlay_mode = false
	world.player.frozen = false
	_clock = Style.label("", "maze", 34, Color(0.95, 0.4, 0.4), 600)
	_clock.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_clock.position = Vector2(0, 2)
	_clock.size = Vector2(640, 50)
	world.ui.add_child(_clock)
	_tick()


func _show() -> void:
	var hour := int(data.get("hour", 3))
	var total := hour * 60 - _minutes
	_clock.text = "%02d:%02d" % [posmod(total / 60, 24), posmod(total, 60)]


func _tick() -> void:
	world.ui.toast("Every clock in here is counting to %02d:00." % int(data.get("hour", 3)), Color(0.95, 0.5, 0.5))
	while _minutes > 0 and not _done:
		_show()
		world.sfx.play("blip_low", -6.0)
		await get_tree().create_timer(5.0).timeout
		_minutes -= 1
	if _done:
		return
	_show()
	_go_dark()


func _go_dark() -> void:
	_dark = true
	world.sfx.play("caught", -4.0)
	world.impact(0.1, 0.8)
	world.blackout(true)
	world.light = minf(world.light, 32.0)
	var corners := [Vector2(40, 40), Vector2(280, 40), Vector2(40, 130), Vector2(280, 130)]
	corners.sort_custom(func(a, b): return a.distance_to(world.player.position) > b.distance_to(world.player.position))
	world.spawn_memory(String(world.rooms[room_id].get("memory", "")), corners[0])
	world.memory_picked.connect(_on_memory, CONNECT_ONE_SHOT)
	world.summon_shadow()
	var tw := create_tween()
	tw.tween_property(_clock, "modulate:a", 0.0, 3.0)


func _process(_delta: float) -> void:
	if not _done and world.room_id != room_id:
		_cleanup()
		abort()


func _on_memory(_id: String) -> void:
	_cleanup()
	finish({})


func _cleanup() -> void:
	if _dark:
		world.blackout(false)
	if is_instance_valid(_clock):
		_clock.queue_free()
