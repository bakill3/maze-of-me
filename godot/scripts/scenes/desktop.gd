extends MazeScene
## The Desktop (Act I memory room). Your computer, inside the maze: your sites as icons, your
## name on the taskbar, and windows that open by themselves and type your searches. Close them
## (click the x, or press E for the newest). They come back faster. Then something stays open.

const NEED_CLOSED := 8

var _windows: Array[PanelContainer] = []
var _closed := 0
var _spawn_in := 1.0
var _clock: Label
var _ending := false


func begin() -> void:
	make_overlay(Color(0.04, 0.05, 0.09, 1.0))
	var wall := TextureRect.new()  # a faint lantern glow as wallpaper
	wall.texture = Tiles.light_texture()
	wall.position = Vector2(170, -60)
	wall.size = Vector2(300, 300)
	wall.modulate = Color(0.4, 0.45, 0.8, 0.25)
	wall.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(wall)
	var icons: Array = data.get("sites", []) + data.get("games", [])
	for i in mini(icons.size(), 8):
		var icon := ColorRect.new()
		icon.color = Color(0.3, 0.4, 0.7).lerp(Color(0.8, 0.6, 0.4), float(i) / 8.0)
		icon.position = Vector2(18 + (i / 5) * 76, 14 + (i % 5) * 52)
		icon.size = Vector2(22, 22)
		root.add_child(icon)
		text(root, String(icons[i]), "ui", 8, Color(0.85, 0.85, 0.95), icon.position + Vector2(-26, 24), 74)
	var bar := ColorRect.new()
	bar.color = Color(0.06, 0.07, 0.12, 0.95)
	bar.position = Vector2(0, 336)
	bar.size = Vector2(640, 24)
	root.add_child(bar)
	var who := String(data.get("machine", "")) if String(data.get("machine", "")) != "" else String(data.get("name", ""))
	text(root, who, "ui", 10, Color(0.8, 0.8, 0.9), Vector2(10, 340), 300, false)
	_clock = text(root, "", "ui", 10, Color(0.8, 0.8, 0.9), Vector2(540, 340), 90, false)
	world.sfx.play("blip", -8.0)


func _process(delta: float) -> void:
	if _done or root == null:
		return
	var t := Time.get_time_dict_from_system()
	_clock.text = "%02d:%02d" % [t["hour"], t["minute"]]
	if _ending:
		return
	_spawn_in -= delta
	if _spawn_in <= 0.0:
		_spawn_in = maxf(0.55, 1.9 - _closed * 0.17)
		if _windows.size() < 7:
			_open_window()


func _open_window() -> void:
	var kinds: Array = []
	if not data.get("sites", []).is_empty():
		kinds.append("site")
	if not data.get("searches", []).is_empty():
		kinds += ["search", "search"]
	if String(data.get("machine", "")) != "":
		kinds.append("terminal")
	if not data.get("games", []).is_empty():
		kinds.append("game")
	if kinds.is_empty():
		kinds.append("hello")
	var kind: String = kinds[randi() % kinds.size()]
	var title := "Notepad"
	var body := "Hello."
	match kind:
		"site":
			title = String(data["sites"][randi() % data["sites"].size()])
			body = "You open this more than anything else."
		"search":
			title = "Search"
			body = String(data["searches"][randi() % data["searches"].size()])
		"terminal":
			title = "Terminal"
			body = "> whoami\n" + String(data["machine"])
		"game":
			title = String(data["games"][randi() % data["games"].size()])
			body = "Still running."
		"hello":
			body = "Hello, %s." % data.get("name", "you")
	var w := PanelContainer.new()
	var solid := StyleBoxFlat.new()  # opaque, like a real window: what's behind is hidden
	solid.bg_color = Color(0.08, 0.08, 0.13)
	solid.border_color = Color(0.45, 0.42, 0.65)
	solid.set_border_width_all(1)
	solid.set_content_margin_all(8)
	w.add_theme_stylebox_override("panel", solid)
	w.position = Vector2(randf_range(110, 400), randf_range(20, 230))
	w.custom_minimum_size = Vector2(200, 84)
	var col := VBoxContainer.new()
	w.add_child(col)
	var head := HBoxContainer.new()
	col.add_child(head)
	var t := Style.label(title, "ui", 10, Style.AMBER, 600)
	t.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	head.add_child(t)
	var x := Button.new()
	x.text = "x"
	x.focus_mode = Control.FOCUS_NONE
	x.pressed.connect(_close.bind(w))
	head.add_child(x)
	var b := Style.label("", "ui", 12, Color(0.9, 0.9, 0.95))
	b.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	b.custom_minimum_size = Vector2(190, 40)
	col.add_child(b)
	root.add_child(w)
	_windows.append(w)
	world.sfx.play("blip_low", -10.0, 0.2)
	for i in body.length():  # it types, as if someone else is at your keyboard
		if not is_instance_valid(b):
			return
		b.text = body.substr(0, i + 1)
		await get_tree().create_timer(0.03).timeout


func _close(w: PanelContainer) -> void:
	if _ending or not is_instance_valid(w):
		return
	_windows.erase(w)
	w.queue_free()
	_closed += 1
	world.sfx.play("blip", -12.0, 0.1)
	if _closed >= NEED_CLOSED:
		_still_here()


func _still_here() -> void:
	_ending = true
	for w in _windows:
		if is_instance_valid(w):
			var title := (w.get_child(0).get_child(0).get_child(0)) as Label
			title.text = "I'm still here."
	await get_tree().create_timer(1.4).timeout
	world.ui.flash_word("I'm still here")
	var black := ColorRect.new()
	black.color = Color(0, 0, 0, 0)
	black.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_child(black)
	var tw := create_tween()
	tw.tween_property(black, "color:a", 1.0, 0.25)
	await tw.finished
	speak("I'm still here.", "shadow")
	await get_tree().create_timer(1.4).timeout
	finish({})


func _input(event: InputEvent) -> void:
	if event.is_action_pressed("interact") and not _windows.is_empty():
		get_viewport().set_input_as_handled()
		_close(_windows.back())
		return
	super(event)
