class_name GameUI
extends CanvasLayer
## Everything drawn on top of the world: title cards, captions, prompts, dialogue, puzzles, memories, choices.

signal said(text: String)
signal dialogue_closed
signal puzzle_chosen(index: int)
signal puzzle_ordered(order: Array)
signal puzzle_closed
signal memory_closed
signal choice_made(index: int)

const TEXT := Color(0.92, 0.9, 0.95)
const DIM := Color(0.62, 0.6, 0.7)
const GOOD := Style.GOOD
const BAD := Style.BAD

var theme_res: Theme
var _title_box: VBoxContainer
var _act_label: Label
var _title_label: Label
var _caption: Label
var _prompt: Label
var _inventory: Label
var _toast: Label

var _dialogue: PanelContainer
var _portrait: TextureRect
var _portrait_glow: TextureRect
var _speaker: Label
var _you_said: Label
var _reply: RichTextLabel
var _entry: LineEdit
var _hint: Label

var _puzzle: PanelContainer
var _puzzle_question: Label
var _puzzle_buttons: Array[Button] = []
var _puzzle_result: Label
var _puzzle_answered := false
var _portrait_color := Color.WHITE
var _puzzle_mode := "choice"  # or "order": pick every option, first to last
var _puzzle_options: Array = []
var _order: Array = []

var _memory: PanelContainer
var _memory_name: Label
var _memory_text: Label

var _choice: PanelContainer
var _choice_question: Label
var _choice_list: VBoxContainer
var _choice_count := 0

var _tweens := {}

var _root: Control
var _objective: Label
var _lantern: LanternIcon
var minimap: Minimap
var _cinema: ColorRect
var _cinema_title: Label
var _cinema_sub: Label
var _cinema_line: ColorRect
var _pause: PanelContainer


func _init() -> void:
	layer = 10
	theme_res = make_theme()


func _ready() -> void:
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.theme = theme_res
	add_child(root)
	_root = root

	# The lantern (it *is* your health), and a handwritten objective beside it
	_lantern = LanternIcon.new()
	_lantern.position = Vector2(10, 8)
	root.add_child(_lantern)
	_objective = _label("", 18, Style.AMBER, false, "hand")
	_objective.position = Vector2(42, 8)
	_objective.size = Vector2(420, 40)
	_objective.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	root.add_child(_objective)

	minimap = Minimap.new()
	minimap.position = Vector2(440, 8)
	minimap.size = Vector2(190, 70)
	minimap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(minimap)

	# Room title card
	_title_box = VBoxContainer.new()
	_title_box.position = Vector2(0, 108)
	_title_box.size = Vector2(640, 60)
	_title_box.alignment = BoxContainer.ALIGNMENT_BEGIN
	_title_box.modulate.a = 0.0
	_act_label = _label("", 13, DIM, true, "maze")
	_title_label = _label("", 30, TEXT, true, "maze")
	_title_box.add_child(_act_label)
	_title_box.add_child(_title_label)
	root.add_child(_title_box)

	_caption = _label("", 16, Color(0.88, 0.86, 0.93), true, "maze")
	_caption.position = Vector2(70, 262)
	_caption.size = Vector2(500, 50)
	_caption.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_caption.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	root.add_child(_caption)

	_prompt = _label("", 12, Color(1, 0.95, 0.75), true)
	_prompt.position = Vector2(0, 322)
	_prompt.size = Vector2(640, 20)
	root.add_child(_prompt)

	_inventory = _label("", 15, DIM, false, "hand")
	_inventory.position = Vector2(42, 42)
	_inventory.size = Vector2(300, 16)
	root.add_child(_inventory)

	_toast = _label("", 12, Color(1, 0.8, 0.6), true)
	_toast.position = Vector2(0, 80)
	_toast.size = Vector2(640, 20)
	_toast.modulate.a = 0.0
	root.add_child(_toast)

	_build_dialogue(root)
	_build_puzzle(root)
	_build_memory(root)
	_build_choice(root)

	_pause = _panel(root, Vector2(200, 130), Vector2(240, 100))
	var pcol := VBoxContainer.new()
	pcol.add_theme_constant_override("separation", 8)
	_pause.add_child(pcol)
	pcol.add_child(_label("PAUSED", 16, TEXT, true))
	pcol.add_child(_label("Esc  resume
Q  return to the title (your journey is saved)", 11, DIM, true))

	# Cinematic overlay (act changes), drawn above everything
	_cinema = ColorRect.new()
	_cinema.color = Color(0, 0, 0, 1)
	_cinema.set_anchors_preset(Control.PRESET_FULL_RECT)
	_cinema.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_cinema.modulate.a = 0.0
	root.add_child(_cinema)
	_cinema_title = _label("", 34, Color(0.95, 0.9, 1.0), true, "maze")
	_cinema_title.position = Vector2(0, 140)
	_cinema_title.size = Vector2(640, 40)
	_cinema.add_child(_cinema_title)
	_cinema_sub = _label("", 17, DIM, true, "maze")
	_cinema_sub.position = Vector2(60, 186)
	_cinema_sub.size = Vector2(520, 60)
	_cinema_sub.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_cinema.add_child(_cinema_sub)
	_cinema_line = ColorRect.new()  # a thin line of light that opens between title and subtitle
	_cinema_line.color = Color(1.0, 0.8, 0.5, 0.8)
	_cinema_line.position = Vector2(320, 183)
	_cinema_line.size = Vector2(0, 1)
	_cinema_line.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_cinema.add_child(_cinema_line)


# ---------------------------------------------------------------------- building blocks
static func make_theme() -> Theme:
	return Style.make_theme()


func _label(text: String, size: int, color: Color, centered: bool, kind: String = "ui") -> Label:
	var l := Label.new()
	l.text = text
	l.label_settings = Style.label_settings(kind, size, color, 600 if kind == "maze" else 500)
	if centered:
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l


func _panel(root: Control, pos: Vector2, size: Vector2) -> PanelContainer:
	var p := PanelContainer.new()
	p.position = pos
	p.size = size
	p.visible = false
	root.add_child(p)
	return p


func _type(label: Control, text: String, chars_per_sec: float = 45.0) -> void:
	label.set("text", text)
	label.set("visible_ratio", 0.0)
	if _tweens.has(label) and _tweens[label].is_valid():
		_tweens[label].kill()
	var tw := create_tween()
	var plain := text.length() if label is Label else (label as RichTextLabel).get_parsed_text().length()
	tw.tween_property(label, "visible_ratio", 1.0, maxf(0.2, plain / chars_per_sec))
	_tweens[label] = tw


func _fade(node: CanvasItem, to: float, time: float) -> Tween:
	if _tweens.has(node) and _tweens[node].is_valid():
		_tweens[node].kill()
	var tw := create_tween()
	tw.tween_property(node, "modulate:a", to, time)
	if to >= 1.0 and node is Control and node is PanelContainer:
		# panels open with a small eased settle, not a flat fade
		var c := node as Control
		c.pivot_offset = c.size / 2.0
		c.scale = Vector2(0.96, 0.96)
		tw.parallel().tween_property(c, "scale", Vector2.ONE, time * 1.4).set_trans(Tween.TRANS_BACK).set_ease(
			Tween.EASE_OUT)
	_tweens[node] = tw
	return tw


# ---------------------------------------------------------------------- HUD
func show_title_card(act_text: String, title: String) -> void:
	_act_label.text = act_text
	_title_label.text = title
	var tw := _fade(_title_box, 1.0, 0.8)
	tw.tween_interval(2.6)
	tw.tween_property(_title_box, "modulate:a", 0.0, 1.2)


func show_caption(text: String, hold: float = 7.0, always: bool = false) -> void:
	if not Prefs.get_value("subtitles", true) and not always:
		return
	if _tweens.has("caption_hold") and _tweens["caption_hold"].is_valid():
		_tweens["caption_hold"].kill()  # a new room replaces the old caption instead of stacking on it
	_caption.modulate.a = 1.0
	_type(_caption, text, 55.0)
	var tw := create_tween()
	_tweens["caption_hold"] = tw
	tw.tween_interval(hold + text.length() / 55.0)
	tw.tween_property(_caption, "modulate:a", 0.0, 1.5)


func set_prompt(text: String) -> void:
	_prompt.text = text


## Keep "carrying: ..." just below the objective, however many lines it wraps to.
func _place_inventory() -> void:
	var lines := maxi(1, _objective.get_line_count())
	_inventory.position.y = _objective.position.y + lines * _objective.get_line_height() + 2


func set_inventory(names: Array) -> void:
	_inventory.text = "" if names.is_empty() else "carrying: " + ", ".join(names)


func toast(text: String, color: Color = Color(1, 0.8, 0.6)) -> void:
	_toast.text = text
	_toast.label_settings.font_color = color
	var tw := _fade(_toast, 1.0, 0.3)
	tw.tween_interval(2.5)
	tw.tween_property(_toast, "modulate:a", 0.0, 0.8)


func set_objective(text: String) -> void:
	if text == _objective.text:
		return
	_objective.text = text
	show_objective()
	_place_inventory.call_deferred()


## The objective glows in, stays a few seconds, then fades: it returns when it changes or on pause.
func show_objective(hold: float = 7.0) -> void:
	if _tweens.has("objective") and _tweens["objective"].is_valid():
		_tweens["objective"].kill()
	_objective.modulate = Color(1.6, 1.4, 1.0, 1.0)
	var tw := create_tween()
	tw.tween_property(_objective, "modulate", Color.WHITE, 1.2)
	tw.tween_interval(hold)
	tw.tween_property(_objective, "modulate:a", 0.0, 2.0)
	_tweens["objective"] = tw


## value 0..100. The bar warms from red to amber as it fills.
func set_light(value: float) -> void:
	_lantern.level = clampf(value / 100.0, 0.0, 1.0)


## Full-screen title between acts. Await the returned signal.
func cinematic(title: String, subtitle: String, hold: float = 2.5) -> Signal:
	_cinema_title.text = title
	_cinema_sub.text = subtitle
	# the title rises into place, the line opens outwards, then the subtitle surfaces
	_cinema_title.position.y = 150
	_cinema_title.modulate.a = 0.0
	_cinema_sub.modulate.a = 0.0
	_cinema_line.position.x = 320
	_cinema_line.size.x = 0
	var tw := create_tween()
	tw.tween_property(_cinema, "modulate:a", 1.0, 0.6)
	tw.tween_property(_cinema_title, "modulate:a", 1.0, 0.9)
	tw.parallel().tween_property(_cinema_title, "position:y", 140.0, 1.2).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_OUT)
	tw.parallel().tween_property(_cinema_line, "size:x", 240.0, 1.2).set_trans(Tween.TRANS_SINE)
	tw.parallel().tween_property(_cinema_line, "position:x", 200.0, 1.2).set_trans(Tween.TRANS_SINE)
	tw.tween_property(_cinema_sub, "modulate:a", 1.0, 0.7)
	tw.tween_interval(maxf(0.4, hold - 1.4))
	tw.tween_property(_cinema, "modulate:a", 0.0, 1.2)
	return tw.finished


func show_pause(on: bool) -> void:
	_pause.visible = on
	if on:
		show_objective(30.0)


func is_busy() -> bool:
	return _dialogue.visible or _puzzle.visible or _memory.visible or _choice.visible


# ---------------------------------------------------------------------- dialogue
func _build_dialogue(root: Control) -> void:
	_dialogue = _panel(root, Vector2(36, 192), Vector2(568, 150))
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	_dialogue.add_child(row)
	var portrait_box := Control.new()
	portrait_box.custom_minimum_size = Vector2(64, 64)
	portrait_box.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	row.add_child(portrait_box)
	_portrait_glow = TextureRect.new()
	_portrait_glow.texture = Tiles.light_texture()
	_portrait_glow.position = Vector2(-28, -28)
	_portrait_glow.size = Vector2(120, 120)
	_portrait_glow.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var glow_mat := CanvasItemMaterial.new()
	glow_mat.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	_portrait_glow.material = glow_mat
	portrait_box.add_child(_portrait_glow)
	_portrait = TextureRect.new()
	_portrait.custom_minimum_size = Vector2(64, 64)
	_portrait.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_portrait.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	_portrait.size = Vector2(64, 64)
	portrait_box.add_child(_portrait)
	var col := VBoxContainer.new()
	col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	col.add_theme_constant_override("separation", 4)
	row.add_child(col)
	_speaker = _label("", 19, TEXT, false, "maze")
	_you_said = _label("", 11, DIM, false)
	_you_said.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_reply = RichTextLabel.new()
	_reply.bbcode_enabled = true
	_reply.fit_content = true
	_reply.scroll_active = false
	_reply.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_reply.add_theme_font_size_override("normal_font_size", 13)
	_reply.add_theme_color_override("default_color", TEXT)
	_reply.add_theme_constant_override("outline_size", 3)
	_reply.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.8))
	_reply.custom_minimum_size = Vector2(460, 30)
	_reply.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_entry = LineEdit.new()
	_entry.placeholder_text = "Say anything..."
	_entry.max_length = 280
	_entry.text_submitted.connect(_on_submit)
	_hint = _label("Enter to speak  ·  Esc to step away", 10, DIM, false)
	for c in [_speaker, _you_said, _reply, _entry, _hint]:
		col.add_child(c)


var _effect := ""


## effect: "" | "wave" | "shake" - how this character's words move on screen.
func open_dialogue(who: String, color: Color, portrait: Texture2D, opening: String, effect: String = "",
		duration: float = 0.0) -> void:
	_effect = effect
	_portrait.texture = portrait
	_portrait.modulate = color
	_portrait.material = null
	# in the silhouette style, sprite portraits become silhouettes too (photos stay photos)
	_portrait_color = color
	if Art.style() == "abstract" and portrait != null and portrait.get_width() <= 32:
		_portrait.material = Art.silhouette_material(color)
		_portrait.modulate = Color.WHITE
	# the portrait breathes, slowly
	_portrait.pivot_offset = _portrait.custom_minimum_size / 2.0
	if not _tweens.has("breath") or not (_tweens["breath"] as Tween).is_valid():
		var breath := create_tween().set_loops()
		breath.tween_property(_portrait, "scale", Vector2(1.03, 1.03), 1.8).set_trans(Tween.TRANS_SINE)
		breath.tween_property(_portrait, "scale", Vector2.ONE, 1.8).set_trans(Tween.TRANS_SINE)
		_tweens["breath"] = breath
	_speaker.text = who
	_speaker.label_settings.font_color = color
	_you_said.text = ""
	_type(_reply, _styled(opening), _speed(opening, duration))
	_entry.text = ""
	_entry.editable = true
	_caption.modulate.a = 0.0
	_dialogue.visible = true
	_dialogue.modulate.a = 0.0
	_fade(_dialogue, 1.0, 0.25)
	_entry.grab_focus.call_deferred()


## One word or phrase, huge and red, for a fraction of a second. Then gone, as if it never was.
func flash_word(text: String) -> void:
	var l := _label(text.to_upper(), 30, Color(0.85, 0.12, 0.15), true, "maze")
	l.size = Vector2(640, 60)
	l.position = Vector2(0, 150)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(l)
	await get_tree().create_timer(0.11).timeout
	l.queue_free()


func set_portrait_color(color: Color) -> void:
	if _portrait.material is ShaderMaterial:
		(_portrait.material as ShaderMaterial).set_shader_parameter("rim", color)
		_portrait_color = color
	else:
		_portrait.modulate = color


## How much this character trusts you, shown as the light behind them: warm amber to cold blue.
func set_trust(trust: int) -> void:
	var t := clampf(trust / 5.0, -1.0, 1.0)
	var col := Color(0.55, 0.5, 0.6).lerp(Style.AMBER, t) if t >= 0 else Color(0.55, 0.5, 0.6).lerp(
		Color(0.35, 0.55, 1.0), -t)
	var alpha := 0.18 + absf(t) * 0.3
	create_tween().tween_property(_portrait_glow, "modulate", Color(col.r, col.g, col.b, alpha), 0.8)
	# a silhouette's rim warms or cools with trust too: lit by the mood between you
	if _portrait.material is ShaderMaterial:
		var rim := _portrait_color.lerp(Style.AMBER, t * 0.6) if t >= 0 else _portrait_color.lerp(
			Color(0.4, 0.6, 1.0), -t * 0.7)
		(_portrait.material as ShaderMaterial).set_shader_parameter("rim", rim)


func dialogue_thinking() -> void:
	_entry.editable = false
	_reply.text = "..."
	_reply.visible_ratio = 1.0
	var tw := create_tween().set_loops(0)
	_tweens["thinking"] = tw
	tw.tween_property(_reply, "modulate:a", 0.35, 0.5)
	tw.tween_property(_reply, "modulate:a", 1.0, 0.5)


func _styled(text: String) -> String:
	var safe := text.replace("[", "[lb]")
	match _effect:
		"shake":
			return "[shake rate=10 level=5]%s[/shake]" % safe
		"wave":
			return "[wave amp=10 freq=2]%s[/wave]" % safe
	return safe


## Typing speed: matched to the voice when there is one, so words appear as they're spoken.
func _speed(text: String, duration: float) -> float:
	if duration > 0.3:
		return maxf(8.0, text.length() / (duration * 0.92))
	return 45.0 * float(Prefs.get_value("text_speed", 1.0))


func dialogue_reply(text: String, trust_change: int, duration: float = 0.0) -> void:
	if _tweens.has("thinking") and _tweens["thinking"].is_valid():
		_tweens["thinking"].kill()
	_reply.modulate.a = 1.0
	_type(_reply, _styled(text), _speed(text, duration))
	if trust_change > 0:
		toast("%s seems to trust you more." % _speaker.text, Style.good())
	elif trust_change < 0:
		toast("%s pulls away from you." % _speaker.text, Style.bad())
	_entry.editable = true
	_entry.grab_focus.call_deferred()


## Streaming replies: sentences arrive one by one and are typed in order, each over its voice clip.
var _reply_full := ""
var _append_queue: Array = []
var _appending := false


func dialogue_begin_reply() -> void:
	if _tweens.has("thinking") and _tweens["thinking"].is_valid():
		_tweens["thinking"].kill()
	_reply.modulate.a = 1.0
	_reply_full = ""
	_append_queue.clear()
	_reply.text = ""
	_reply.visible_characters = 0


func dialogue_append(sentence: String, duration: float = 0.0) -> void:
	_append_queue.append([sentence, duration])
	if not _appending:
		_run_append_queue()


func _run_append_queue() -> void:
	_appending = true
	while not _append_queue.is_empty() and _dialogue.visible:
		var item: Array = _append_queue.pop_front()
		var sentence: String = item[0]
		var shown := _reply.get_parsed_text().length() if _reply_full != "" else 0
		_reply_full = sentence if _reply_full == "" else _reply_full + " " + sentence
		_reply.text = _styled(_reply_full)
		_reply.visible_characters = shown
		var total := _reply.get_parsed_text().length()
		var tw := create_tween()
		tw.tween_property(_reply, "visible_characters", total, maxf(0.15, sentence.length() / _speed(sentence, item[1])))
		await tw.finished
	_appending = false


func dialogue_reply_done(trust_change: int) -> void:
	if trust_change > 0:
		toast("%s seems to trust you more." % _speaker.text, Style.good())
	elif trust_change < 0:
		toast("%s pulls away from you." % _speaker.text, Style.bad())
	_entry.editable = true
	_entry.grab_focus.call_deferred()


func close_dialogue() -> void:
	_dialogue.visible = false
	_append_queue.clear()
	_entry.release_focus()
	dialogue_closed.emit()


func _on_submit(text: String) -> void:
	text = text.strip_edges()
	if text.is_empty() or not _entry.editable:
		return
	_you_said.text = "You: " + text
	_entry.text = ""
	said.emit(text)


# ---------------------------------------------------------------------- puzzle
func _build_puzzle(root: Control) -> void:
	_puzzle = _panel(root, Vector2(110, 70), Vector2(420, 220))
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 6)
	_puzzle.add_child(col)
	col.add_child(_label("THE LOCK SPEAKS", 10, DIM, true))
	_puzzle_question = _label("", 18, TEXT, true, "maze")
	_puzzle_question.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_puzzle_question.custom_minimum_size = Vector2(390, 36)
	col.add_child(_puzzle_question)
	for i in 4:
		var b := Button.new()
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		b.pressed.connect(_on_puzzle_choice.bind(i))
		col.add_child(b)
		_puzzle_buttons.append(b)
	_puzzle_result = _label("", 12, TEXT, true)
	_puzzle_result.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	col.add_child(_puzzle_result)


func open_puzzle(question: String, options: Array, mode: String = "choice") -> void:
	_puzzle_answered = false
	_puzzle_mode = mode
	_puzzle_options = options
	_order.clear()
	_type(_puzzle_question, question)
	for i in 4:
		var b := _puzzle_buttons[i]
		b.disabled = i >= options.size()
		b.modulate = Color.WHITE
	_label_order_buttons()
	_puzzle_result.label_settings.font_color = DIM
	_puzzle_result.text = "Choose them in order. Choose one again to take it back." if mode == "order" else ""
	_puzzle.visible = true
	_puzzle.modulate.a = 0.0
	_fade(_puzzle, 1.0, 0.3)
	_puzzle_buttons[0].grab_focus.call_deferred()


## Button labels: numbered options, or (ordering locks) the place each one was given.
func _label_order_buttons() -> void:
	for i in 4:
		var b := _puzzle_buttons[i]
		if i >= _puzzle_options.size():
			b.text = ""
		elif _puzzle_mode == "order":
			var place := _order.find(i)
			b.text = ("%d  ·  %s" % [place + 1, _puzzle_options[i]]) if place >= 0 else ("     %s" % _puzzle_options[i])
			b.modulate = Color(1.0, 0.9, 0.65) if place >= 0 else Color.WHITE
		else:
			b.text = "%d.  %s" % [i + 1, _puzzle_options[i]]


func show_puzzle_result(correct: bool, answer: int, line: String) -> void:
	_puzzle_answered = true
	for i in 4:
		_puzzle_buttons[i].disabled = true
		if _puzzle_mode == "order":
			_puzzle_buttons[i].modulate = GOOD if correct else Color(1, 1, 1, 0.5)
		elif i == answer:
			_puzzle_buttons[i].modulate = GOOD
		else:
			_puzzle_buttons[i].modulate = Color(1, 1, 1, 0.35)
	_puzzle_result.label_settings.font_color = GOOD if correct else BAD
	_type(_puzzle_result, line + "\n[E] continue")


func _on_puzzle_choice(i: int) -> void:
	if _puzzle_answered:
		return
	if _puzzle_mode == "order":
		var place := _order.find(i)
		if place >= 0:
			_order.resize(place)  # take it back, and everything chosen after it
		else:
			_order.append(i)
		_label_order_buttons()
		if _order.size() < _puzzle_options.size():
			return
		for b in _puzzle_buttons:
			b.disabled = true
		puzzle_ordered.emit(_order.duplicate())
		return
	for b in _puzzle_buttons:
		b.disabled = true
	puzzle_chosen.emit(i)


# ---------------------------------------------------------------------- memory
func _build_memory(root: Control) -> void:
	_memory = _panel(root, Vector2(150, 100), Vector2(340, 140))
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 8)
	_memory.add_child(col)
	col.add_child(_label("YOU PICK UP", 10, DIM, true))
	_memory_name = _label("", 22, Color(1, 0.9, 0.7), true, "maze")
	col.add_child(_memory_name)
	_memory_text = _label("", 13, TEXT, true)
	_memory_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_memory_text.custom_minimum_size = Vector2(310, 40)
	col.add_child(_memory_text)
	col.add_child(_label("[E] keep it", 10, DIM, true))


func open_memory(title: String, text: String) -> void:
	_memory_name.text = title
	_type(_memory_text, text, 35.0)
	_memory.visible = true
	_memory.modulate.a = 0.0
	_fade(_memory, 1.0, 0.4)


# ---------------------------------------------------------------------- final choice
func _build_choice(root: Control) -> void:
	_choice = _panel(root, Vector2(120, 80), Vector2(400, 200))
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 8)
	_choice.add_child(col)
	col.add_child(_label("THE HEART OF THE MAZE ASKS", 10, DIM, true))
	_choice_question = _label("", 19, TEXT, true, "maze")
	_choice_question.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_choice_question.custom_minimum_size = Vector2(370, 40)
	col.add_child(_choice_question)
	_choice_list = VBoxContainer.new()
	col.add_child(_choice_list)


func open_choice(question: String, options: Array) -> void:
	_type(_choice_question, question)
	for c in _choice_list.get_children():
		c.queue_free()
	_choice_count = options.size()
	for i in options.size():
		var b := Button.new()
		b.text = "%d.  %s" % [i + 1, options[i]]
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.pressed.connect(func(): _pick_choice(i))
		_choice_list.add_child(b)
	_choice.visible = true
	_choice.modulate.a = 0.0
	_fade(_choice, 1.0, 0.5)


func choice_waiting(text: String) -> void:
	for b in _choice_list.get_children():
		(b as Button).disabled = true
	_type(_choice_question, text)


func _pick_choice(i: int) -> void:
	for b in _choice_list.get_children():
		(b as Button).disabled = true
	choice_made.emit(i)


func close_choice() -> void:
	_choice.visible = false


# ---------------------------------------------------------------------- keys
func _input(event: InputEvent) -> void:
	if not (event is InputEventKey and event.pressed and not event.echo):
		return
	var key := (event as InputEventKey).physical_keycode
	if _dialogue.visible and event.is_action_pressed("cancel"):
		close_dialogue()
		get_viewport().set_input_as_handled()
	elif _puzzle.visible:
		if not _puzzle_answered and key >= KEY_1 and key <= KEY_4:
			_on_puzzle_choice(key - KEY_1)
			get_viewport().set_input_as_handled()
		elif _puzzle_answered and (event.is_action_pressed("interact") or event.is_action_pressed("cancel")
				or key == KEY_ENTER):
			_puzzle.visible = false
			puzzle_closed.emit()
			get_viewport().set_input_as_handled()
	elif _memory.visible and (event.is_action_pressed("interact") or event.is_action_pressed("cancel")
			or key == KEY_ENTER):
		_memory.visible = false
		memory_closed.emit()
		get_viewport().set_input_as_handled()
	elif _choice.visible and key >= KEY_1 and key < KEY_1 + _choice_count:
		_pick_choice(key - KEY_1)
		get_viewport().set_input_as_handled()
