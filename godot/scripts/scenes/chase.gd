extends MazeScene
## The Chase (Act III hall). The last lock opens and the Shadow is already in the room, and this
## time it doesn't wander. Run for the north door. Your night searches flare up on the walls.

const GATE_SECONDS := 7.0

var _flare_in := 0.4
var _gate: StaticBody2D
var _gate_bar: ColorRect
var _left := GATE_SECONDS
var _summoned := false


func begin() -> void:
	overlay_mode = false
	can_abort = false
	world.player.frozen = false
	# the gate grinds open slowly, and something is already in the room with you
	var cells: Array = world._door_tiles("N")
	var c := Vector2.ZERO
	for cell in cells:
		c += world._cell_pos(cell)
	c /= maxf(1.0, cells.size())
	_gate = StaticBody2D.new()
	var shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(cells.size() * World.T, World.T)
	shape.shape = rect
	_gate.add_child(shape)
	_gate.position = c
	_gate_bar = ColorRect.new()
	_gate_bar.color = Color(0.95, 0.35, 0.35, 0.8)
	_gate_bar.size = Vector2(rect.size.x, 3)
	_gate_bar.position = Vector2(-rect.size.x / 2.0, 6)
	_gate.add_child(_gate_bar)
	world.add_to_room(_gate)
	world.ui.toast("The gate is opening. Slowly. Stay away from it.", Color(0.95, 0.35, 0.35))
	world._shake = 0.6
	await get_tree().create_timer(1.2).timeout
	if _done:
		return
	world.summon_shadow(true)
	_summoned = true


func _process(delta: float) -> void:
	if _done:
		return
	if world.room_id != room_id or (_summoned and world._stalker == null):
		finish({})  # through the door (or caught): the chase is over either way
		return
	if _left > 0.0:
		_left -= delta
		if is_instance_valid(_gate_bar):
			_gate_bar.scale.x = maxf(0.0, _left / GATE_SECONDS)
		if _left <= 0.0 and is_instance_valid(_gate):
			_gate.queue_free()
			world.sfx.play("unlock", -4.0)
			world.ui.toast("RUN.", Color(0.95, 0.35, 0.35))
	_flare_in -= delta
	if _flare_in <= 0.0:
		_flare_in = randf_range(0.35, 0.7)
		var words: Array = data.get("words", [])
		if words.is_empty():
			return
		var l := Style.label(String(words[randi() % words.size()]), "hand", 9, Color(0.95, 0.3, 0.3, 0.9))
		l.label_settings.font_size = 9
		l.position = Vector2(randf_range(20, 230), [randf_range(10, 30), randf_range(132, 150)].pick_random())
		l.rotation = randf_range(-0.1, 0.1)
		var m := CanvasItemMaterial.new()
		m.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
		l.material = m
		world.add_to_room(l)
		var tw := l.create_tween()
		tw.tween_interval(0.6)
		tw.tween_property(l, "modulate:a", 0.0, 0.8)
		tw.tween_callback(l.queue_free)
