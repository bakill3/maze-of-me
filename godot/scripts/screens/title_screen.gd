class_name TitleScreen
extends Control
## Title: the living maze backdrop, the name, the player's face, and the main menu.

signal chosen(action: String)  # "continue", "new", "journal", "settings", "credits", "quit"

var _status: Label
var _menu: VBoxContainer


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := ColorRect.new()
	bg.color = Style.INK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	add_child(MazeBackdrop.new())

	var title := Style.label("MAZE OF ME", "maze", 54, Color(0.95, 0.9, 1.0), 600)
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title.position = Vector2(0, 38)
	title.size = Vector2(640, 70)
	title.modulate.a = 0.0
	add_child(title)
	create_tween().tween_property(title, "modulate:a", 1.0, 2.5)
	var sub := Style.label("a maze built from your own life", "maze", 17, Style.DIM, 500)
	sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	sub.position = Vector2(0, 102)
	sub.size = Vector2(640, 24)
	add_child(sub)

	var face := Art.player_portrait()
	if face:
		var frame := TextureRect.new()
		frame.texture = face
		frame.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		frame.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		frame.position = Vector2(298, 6)
		frame.size = Vector2(44, 44)
		frame.modulate = Color(0.85, 0.8, 1.0, 0.0)
		add_child(frame)
		create_tween().tween_property(frame, "modulate:a", 0.85, 3.5)

	_menu = VBoxContainer.new()
	_menu.position = Vector2(240, 160)
	_menu.size = Vector2(160, 150)
	_menu.add_theme_constant_override("separation", 3)
	add_child(_menu)

	_status = Style.label("Waking the brain...", "maze", 14, Color(0.78, 0.74, 0.88), 500)
	_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_status.position = Vector2(60, 126)
	_status.size = Vector2(520, 32)
	add_child(_status)


func set_status(text: String) -> void:
	_status.text = text


## Build the menu. `ready` is false while the brain is still waking up.
func set_menu(has_save: bool, ready: bool) -> void:
	for c in _menu.get_children():
		c.queue_free()
	var items: Array = []
	if ready and has_save:
		items.append(["Continue your journey", "continue"])
	if ready:
		items.append(["New journey", "new"])
	items += [["Journal", "journal"], ["Settings", "settings"], ["Credits", "credits"], ["Leave", "quit"]]
	for item in items:
		var b := Button.new()
		b.text = item[0]
		b.custom_minimum_size = Vector2(160, 22)
		b.add_theme_font_size_override("font_size", Style.size(12))
		for state in ["normal", "hover", "pressed", "focus", "disabled"]:
			var box := get_theme_stylebox(state, "Button").duplicate() as StyleBox
			box.content_margin_top = 3
			box.content_margin_bottom = 3
			b.add_theme_stylebox_override(state, box)  # slimmer, so six options fit
		b.pressed.connect(_choose.bind(item[1]))
		_menu.add_child(b)
	(_menu.get_child(0) as Button).grab_focus.call_deferred()


func _choose(action: String) -> void:
	if action in ["continue", "new", "quit"]:
		for b in _menu.get_children():
			(b as Button).disabled = true  # these start something: never twice
	chosen.emit(action)
