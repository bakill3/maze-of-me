class_name SettingsScreen
extends Control
## Settings in five tabs. Player settings save to user://settings.cfg (Prefs); AI and data
## settings go to the brain. Everything takes effect immediately.

signal closed
signal data_requested

var _waiting_for_key := ""  # action being rebound
var _key_buttons: Dictionary = {}


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := ColorRect.new()
	bg.color = Style.INK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var heading := Style.label("SETTINGS", "maze", 26, Color(0.95, 0.9, 1.0), 600)
	heading.position = Vector2(40, 14)
	add_child(heading)

	var tabs := TabContainer.new()
	tabs.position = Vector2(40, 54)
	tabs.size = Vector2(560, 262)
	add_child(tabs)
	for t in [_sound_tab(), _text_tab(), _display_tab(), _controls_tab(), _ai_tab()]:
		tabs.add_child(_scroll(t))

	var back := Button.new()
	back.text = "Back"
	back.position = Vector2(500, 324)
	back.size = Vector2(100, 26)
	back.pressed.connect(func(): closed.emit())
	add_child(back)
	var reset := Button.new()
	reset.text = "Reset to defaults"
	reset.position = Vector2(40, 324)
	reset.size = Vector2(150, 26)
	reset.pressed.connect(_reset)
	add_child(reset)
	tabs.get_tab_bar().grab_focus.call_deferred()


func _tab(title: String) -> VBoxContainer:
	var box := VBoxContainer.new()
	box.name = title
	box.add_theme_constant_override("separation", 4)
	return box


## Long tabs scroll instead of spilling over the buttons below.
func _scroll(box: VBoxContainer) -> ScrollContainer:
	var sc := ScrollContainer.new()
	sc.name = box.name
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	sc.follow_focus = true  # keyboard and controller focus scrolls the tab
	box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sc.add_child(box)
	return sc


func _row(parent: Control, label_text: String, control: Control) -> void:
	var row := HBoxContainer.new()
	var l := Style.label(label_text, "ui", 12, Style.TEXT, 500)
	l.custom_minimum_size = Vector2(200, 0)
	row.add_child(l)
	control.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(control)
	parent.add_child(row)


func _slider(key: String, lo: float, hi: float, step: float) -> HSlider:
	var s := HSlider.new()
	s.min_value = lo
	s.max_value = hi
	s.step = step
	s.value = float(Prefs.get_value(key))
	s.custom_minimum_size = Vector2(200, 18)
	s.value_changed.connect(func(v): Prefs.set_value(key, v))
	return s


func _check(key: String, text: String) -> CheckBox:
	var c := CheckBox.new()
	c.text = text
	c.button_pressed = bool(Prefs.get_value(key))
	c.toggled.connect(func(on): Prefs.set_value(key, on))
	return c


func _sound_tab() -> Control:
	var t := _tab("Sound")
	_row(t, "Master volume", _slider("master_volume", 0.0, 1.0, 0.05))
	_row(t, "Music", _slider("music_volume", 0.0, 1.0, 0.05))
	_row(t, "Voices", _slider("voice_volume", 0.0, 1.0, 0.05))
	_row(t, "Sound effects", _slider("sfx_volume", 0.0, 1.0, 0.05))
	_row(t, "Spoken lines", _check("voices", "Characters and narrator speak"))
	return t


func _text_tab() -> Control:
	var t := _tab("Text")
	_row(t, "Text size", _slider("text_scale", 0.85, 1.4, 0.05))
	_row(t, "Typing speed (no voice)", _slider("text_speed", 0.5, 3.0, 0.25))
	_row(t, "Room captions", _check("subtitles", "Show what the narrator says"))
	_row(t, "Colorblind-safe colours", _check("colorblind", "Blue and orange instead of green and red"))
	t.add_child(Style.label("Text size applies to new screens and rooms.", "ui", 10, Style.DIM))
	return t


func _display_tab() -> Control:
	var t := _tab("Display")
	_row(t, "Fullscreen", _check("fullscreen", "Fill the screen"))
	var res := OptionButton.new()
	for r in Prefs.RESOLUTIONS:
		res.add_item(r)
	res.select(maxi(0, Prefs.RESOLUTIONS.find(String(Prefs.get_value("resolution")))))
	res.item_selected.connect(func(i): Prefs.set_value("resolution", Prefs.RESOLUTIONS[i]))
	_row(t, "Window size", res)
	var q := OptionButton.new()
	for name in ["Low", "Medium", "High"]:
		q.add_item(name)
	q.select(Prefs.quality())
	q.item_selected.connect(func(i): Prefs.set_value("quality", ["low", "medium", "high"][i]))
	_row(t, "Graphics quality", q)
	var art := OptionButton.new()
	var styles := [["abstract", "Light and silhouette"], ["dungeon", "Dark dungeon (needs the art pack)"],
		["interior", "Rooms of your life"]]
	for st in styles:
		art.add_item(st[1])
	var current := Art.style()
	for i in styles.size():
		if styles[i][0] == current:
			art.select(i)
	art.item_selected.connect(func(i): Prefs.set_value("art_style", styles[i][0]))
	_row(t, "Art style (next room)", art)
	_row(t, "Screen shake", _check("screen_shake", "Shake on big moments"))
	_row(t, "Flashes", _check("flashes", "Bright flashes on unlocks"))
	return t


func _controls_tab() -> Control:
	var t := _tab("Controls")
	for action in GameInput.REBINDABLE:
		var b := Button.new()
		b.text = GameInput.key_name(action)
		b.pressed.connect(_start_rebind.bind(action, b))
		_key_buttons[action] = b
		_row(t, GameInput.REBINDABLE[action], b)
	_row(t, "Controller rumble", _check("rumble", "Vibrate on big moments"))
	t.add_child(Style.label("Arrows, Space, Esc and a controller always work too.", "ui", 10, Style.DIM))
	return t


func _ai_tab() -> Control:
	var t := _tab("AI and data")
	var model := OptionButton.new()
	model.add_item("(loading...)")
	model.disabled = true
	_row(t, "Story model", model)
	var story := CheckBox.new()
	story.text = "Story mode: the Shadow can't catch you"
	story.disabled = true
	_row(t, "Difficulty", story)
	var data := Button.new()
	data.text = "Your data: what the maze knows"
	data.pressed.connect(func(): data_requested.emit())
	t.add_child(data)
	_fill_ai(model, story)
	return t


func _fill_ai(model: OptionButton, story: CheckBox) -> void:
	var s := await Brain.get_json("/settings", 5.0)
	if not is_instance_valid(model) or s.has("error"):
		return
	model.clear()
	var models: Array = s.get("models", [])
	var current: String = s.get("current_model", "")
	for m in models:
		model.add_item(String(m))
	if models.is_empty():
		model.add_item("No models found")
	else:
		model.select(maxi(0, models.find(current)))
		model.disabled = false
		model.item_selected.connect(func(i): Brain.post("/settings", {"model": String(models[i])}))
	story.button_pressed = bool(s.get("story_mode", false))
	story.disabled = false
	story.toggled.connect(func(on): Brain.post("/settings", {"story_mode": on}))


func _start_rebind(action: String, b: Button) -> void:
	_waiting_for_key = action
	b.text = "Press a key..."


func _input(event: InputEvent) -> void:
	if _waiting_for_key == "" or not (event is InputEventKey and event.pressed):
		return
	var code := (event as InputEventKey).physical_keycode
	if code != KEY_ESCAPE:
		var keys: Dictionary = Prefs.get_value("keys").duplicate()
		keys[_waiting_for_key] = code
		Prefs.set_value("keys", keys)
	(_key_buttons[_waiting_for_key] as Button).text = GameInput.key_name(_waiting_for_key)
	_waiting_for_key = ""
	get_viewport().set_input_as_handled()


func _reset() -> void:
	Prefs.reset()
	closed.emit()
