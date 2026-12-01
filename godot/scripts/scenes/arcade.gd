extends MazeScene
## 1,027 Hours (Act III, the Shadow). An arcade cabinet running your most played game. Shoot the
## figures (mouse, or move with WASD/arrows and press E). The score is counted in hours. The
## round never really ends: it just jumps to your real number.

const ROUND_SECONDS := 16.0

var _screen: Panel
var _cross: Label
var _score_label: Label
var _targets: Array[ColorRect] = []
var _score := 0
var _time := 0.0
var _spawn_in := 0.6
var _over := false


func begin() -> void:
	make_overlay()
	can_abort = true
	_screen = Panel.new()
	_screen.position = Vector2(110, 40)
	_screen.size = Vector2(420, 250)
	_screen.clip_contents = true
	var box := StyleBoxFlat.new()
	box.bg_color = Color(0.02, 0.03, 0.02)
	box.border_color = Color(1.0, 0.8, 0.5, 0.7)
	box.set_border_width_all(2)
	_screen.add_theme_stylebox_override("panel", box)
	root.add_child(_screen)
	text(root, String(data.get("game", "")).to_upper(), "ui", 12, Color(0.6, 1.0, 0.6), Vector2(0, 18))
	_score_label = text(root, "HOURS 0", "ui", 14, Color(0.6, 1.0, 0.6), Vector2(0, 296))
	_cross = Label.new()
	_cross.text = "+"
	_cross.label_settings = Style.label_settings("ui", 22, Color(1, 1, 1), 600, 0)
	_cross.label_settings.font_size = 22
	_cross.position = Vector2(200, 110)
	_screen.add_child(_cross)
	_screen.gui_input.connect(_on_screen_input)


func _process(delta: float) -> void:
	if _done or _over or _screen == null:
		return
	_time += delta
	var move := Vector2(Input.get_axis("move_left", "move_right"), Input.get_axis("move_up", "move_down"))
	_cross.position = (_cross.position + move * 260.0 * delta).clamp(Vector2(0, 0), _screen.size - Vector2(14, 26))
	_spawn_in -= delta
	if _spawn_in <= 0.0:
		_spawn_in = randf_range(0.5, 0.9)
		var t := ColorRect.new()
		t.color = Color(0.85, 0.25, 0.3)
		t.size = Vector2(12, 22)
		t.position = Vector2(randf_range(10, 390), randf_range(10, 220))
		t.set_meta("born", _time)
		_screen.add_child(t)
		_targets.append(t)
	for fig in _targets.duplicate():  # figures you don't hit vanish after a moment
		if is_instance_valid(fig) and _time - float(fig.get_meta("born", _time)) > 1.3:
			_targets.erase(fig)
			fig.queue_free()
	if _time >= ROUND_SECONDS:
		_game_over()


func _on_screen_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion:
		_cross.position = (event as InputEventMouseMotion).position - Vector2(7, 13)
	elif event is InputEventMouseButton and (event as InputEventMouseButton).pressed:
		_cross.position = (event as InputEventMouseButton).position - Vector2(7, 13)
		_shoot()


func _shoot() -> void:
	if _over:
		return
	world.sfx.play("blip", -10.0, 0.25)
	var aim := _cross.position + Vector2(7, 13)
	for t in _targets:
		if is_instance_valid(t) and aim.distance_to(t.position + t.size / 2.0) < 16.0:
			_targets.erase(t)
			t.queue_free()
			_score += randi_range(3, 9)
			_score_label.text = "HOURS %d" % _score
			return


func _game_over() -> void:
	_over = true
	for t in _targets:
		if is_instance_valid(t):
			t.queue_free()
	_targets.clear()
	var hours := int(data.get("hours", 0))
	var tw := create_tween()
	tw.tween_method(func(v: float): _score_label.text = "HOURS %s" % _commas(int(v)), float(_score), float(hours), 2.5)
	await tw.finished
	if _done:
		return
	text(_screen, "%s HOURS" % _commas(hours), "maze", 28, Color(0.6, 1.0, 0.6), Vector2(0, 100), 420)
	world.sfx.play("caught", -8.0)
	await get_tree().create_timer(1.5).timeout
	var i := await ask(String(data.get("question", "")), data.get("options", []), String(data.get("speaker", "")))
	finish({"choice": i, "score": _score})


static func _commas(n: int) -> String:
	var s := str(n)
	var out := ""
	while s.length() > 3:
		out = "," + s.substr(s.length() - 3) + out
		s = s.substr(0, s.length() - 3)
	return s + out


func _input(event: InputEvent) -> void:
	if event.is_action_pressed("interact") and not _over:
		get_viewport().set_input_as_handled()
		_shoot()
		return
	super(event)
