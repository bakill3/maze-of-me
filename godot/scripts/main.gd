extends Node
## Screens: title -> loading -> intro -> the maze -> ending.

const LOADING_LINES := [
	"Listening to the songs you play when no one is around...",
	"Counting the names you haven't said in a while...",
	"Finding the things you left unfinished...",
	"Reading the shape of your days...",
	"Building the walls out of what you avoid...",
	"Deciding who should be waiting for you...",
]

## Where the player is in the game. Every screen sets this; nothing else decides what's showing.
enum Flow { TITLE, PROBLEM, QUESTIONS, GENERATING, INTRO, PLAYING, ENDING }

var flow: Flow = Flow.TITLE
var _offline_ok := false  # the player chose to play without the AI
var _screen: Control
var _world: World
var _theme: Theme
var _music: AudioStreamPlayer
var _ui_sfx: AudioStreamPlayer
var _ui_streams: Dictionary = {}
var _status: Label
var _waiting_key := false
var _voice: AudioStreamPlayer


func _ready() -> void:
	_setup_input()
	get_tree().auto_accept_quit = false
	_theme = Style.make_theme()
	_music = AudioStreamPlayer.new()
	_music.bus = "Music"
	add_child(_music)
	# interface sounds for every menu: a tick when focus moves, a soft chime on select
	_ui_sfx = AudioStreamPlayer.new()
	_ui_sfx.bus = "SFX"
	add_child(_ui_sfx)
	get_viewport().gui_focus_changed.connect(func(_c): _ui_sound("ui_move"))
	get_tree().node_added.connect(_on_node_added)
	_voice = AudioStreamPlayer.new()
	_voice.volume_db = 2.0
	_voice.bus = "Voice"
	add_child(_voice)
	_play_theme()
	Brain.status_changed.connect(_on_status)
	if OS.get_environment("MAZE_SHOWCASE") != "" and OS.get_environment("MAZE_DEMO") != "":
		DisplayServer.window_set_flag(DisplayServer.WINDOW_FLAG_NO_FOCUS, true)
		_showcase(OS.get_environment("MAZE_SHOWCASE"))
		return
	if OS.get_environment("MAZE_MOCKUP") != "":
		DisplayServer.window_set_flag(DisplayServer.WINDOW_FLAG_NO_FOCUS, true)
		_mockup(OS.get_environment("MAZE_MOCKUP"))
		return
	if OS.get_environment("MAZE_AUTOTEST") != "":
		# Don't take keyboard focus: someone typing elsewhere must not steer the test.
		DisplayServer.window_set_flag(DisplayServer.WINDOW_FLAG_NO_FOCUS, true)
		_autotest(OS.get_environment("MAZE_AUTOTEST"))
		return
	_show_title()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		Brain.quit_game()


func _setup_input() -> void:
	GameInput.setup()


func _play_theme() -> void:
	var path := Brain.repo_root().path_join("main_music.mp3")
	if not FileAccess.file_exists(path):
		return
	var stream := AudioStreamMP3.load_from_file(path)
	if stream == null:
		return
	stream.loop = true
	_music.stream = stream
	_music.volume_db = -8.0
	_music.play()


func _on_node_added(n: Node) -> void:
	if n is BaseButton:
		var b := n as BaseButton
		b.pressed.connect(func():
			var back: bool = b is Button and (b as Button).text in ["Back", "Leave", "Cancel"]
			_ui_sound("ui_back" if back else "ui_select"))


func _ui_sound(name: String) -> void:
	if not _ui_streams.has(name):
		var path := "res://assets/sfx/%s.wav" % name
		_ui_streams[name] = load(path) if ResourceLoader.exists(path) else null
	if _ui_streams[name] == null:
		return
	_ui_sfx.stream = _ui_streams[name]
	_ui_sfx.volume_db = -10.0 if name == "ui_move" else -5.0
	_ui_sfx.play()


func _fade_music(to_db: float, time: float) -> void:
	var tw := create_tween()
	tw.tween_property(_music, "volume_db", to_db, time)


func _on_status(text: String) -> void:
	if is_instance_valid(_status):
		_status.text = text


# ---------------------------------------------------------------------- screen helpers
func _new_screen() -> Control:
	if is_instance_valid(_screen):
		_screen.queue_free()
	if is_instance_valid(_world):
		_world.queue_free()
	var layer := CanvasLayer.new()
	add_child(layer)
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.theme = _theme
	layer.add_child(root)
	root.tree_exiting.connect(layer.queue_free)
	var bg := ColorRect.new()
	bg.color = Color(0.02, 0.02, 0.035)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_child(bg)
	_add_motes(root)
	_screen = root
	return root


func _add_motes(root: Control) -> void:
	var p := CPUParticles2D.new()
	p.texture = Tiles.dot()
	p.amount = 60
	p.lifetime = 9.0
	p.preprocess = 9.0
	p.position = Vector2(320, 180)
	p.emission_shape = CPUParticles2D.EMISSION_SHAPE_RECTANGLE
	p.emission_rect_extents = Vector2(330, 190)
	p.gravity = Vector2(0, -4)
	p.direction = Vector2(0, -1)
	p.spread = 180.0
	p.initial_velocity_min = 2.0
	p.initial_velocity_max = 6.0
	var ramp := Gradient.new()
	ramp.set_color(0, Color(0.7, 0.6, 1.0, 0.0))
	ramp.set_color(1, Color(0.7, 0.6, 1.0, 0.0))
	ramp.add_point(0.5, Color(0.8, 0.7, 1.0, 0.45))
	p.color_ramp = ramp
	root.add_child(p)


## Centred text. Big text speaks in the maze's voice (serif); small text is interface (sans).
func _text(root: Control, text: String, size: int, color: Color, y: float, height: float = 30.0) -> Label:
	var l := Label.new()
	l.text = text
	l.label_settings = Style.label_settings("maze" if size >= 18 else "ui", size, color, 600 if size >= 18 else 500, 3)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.position = Vector2(60, y)
	l.size = Vector2(520, height)
	root.add_child(l)
	return l


func _type(label: Label, chars_per_sec: float) -> Tween:
	label.visible_ratio = 0.0
	var tw := create_tween()
	tw.tween_property(label, "visible_ratio", 1.0, maxf(0.3, label.text.length() / chars_per_sec))
	return tw


func _wait_for_key() -> void:
	_waiting_key = true
	while _waiting_key:
		await get_tree().process_frame


func _unhandled_input(event: InputEvent) -> void:
	if _waiting_key and (event.is_action_pressed("interact") or
			(event is InputEventKey and event.pressed and (event as InputEventKey).physical_keycode == KEY_ENTER)):
		_waiting_key = false
		get_viewport().set_input_as_handled()


# ---------------------------------------------------------------------- title
func _show_title() -> void:
	flow = Flow.TITLE
	if DisplayServer.get_name() != "headless":
		get_window().title = "Maze of Me"
	_fade_music(-8.0, 1.0)
	var root := _new_screen()
	var title := TitleScreen.new()
	root.add_child(title)
	title.chosen.connect(_on_title_choice)
	_status = title._status
	title.set_menu(false, false)

	var ok := await Brain.connect_brain()
	if not is_instance_valid(title):
		return
	if not ok:
		_show_problem("The brain didn't wake up", [
			"The game's brain (a small Python program) couldn't start.",
			"Open a terminal in the project folder and run:  uv sync",
			"Then try again. Details are in mazeofme.log.",
		], false)
		return
	var ai: Dictionary = Brain.health.get("ai_status", {})
	if ai.get("state", "ready") != "ready" and not _offline_ok:
		_show_setup()  # first run (or Ollama stopped): get the model and voices ready, in the game
		return
	var h: Dictionary = Brain.health
	var who: String = h.get("player", "")
	var knows: Array = []
	if h.get("sources", {}).get("spotify", false):
		knows.append("your music")
	if h.get("sources", {}).get("google", false):
		knows.append("your days and the people in them")
	var line := "The maze is awake%s." % (", " + who if who != "" else "")
	if not knows.is_empty():
		line += " It knows " + " and ".join(knows) + "."
	if not h.get("ai", false):
		line += "\n(Playing without the AI: the story uses hand-written text.)"
	if h.get("demo", false):
		line = "DEMO MODE. You are %s, a fictional person. Nothing here is about you." % (who if who != "" else "someone else")
	if String(h.get("archived_save", "")) != "":
		line += "\nAn older journey couldn't be opened, so it was set aside safely."
	title.set_status(line)
	title.set_menu(h.get("has_save", false), true)


func _on_title_choice(action: String) -> void:
	match action:
		"continue":
			_start_run(true)
		"new":
			_begin_new()
		"journal":
			_open_overlay(JournalScreen.new())
		"settings":
			_open_settings()
		"credits":
			_open_overlay(CreditsScreen.new())
		"quit":
			Brain.quit_game()


## A full-screen page over the title (journal, settings, credits, data); closing returns to the title.
func _open_overlay(page: Control) -> void:
	var root := _new_screen()
	root.add_child(page)
	if page.has_signal("closed"):
		page.connect("closed", _show_title)
	if page.has_signal("done"):
		page.connect("done", _show_title)


func _open_settings() -> void:
	var page := SettingsScreen.new()
	_open_overlay(page)
	page.data_requested.connect(func(): _open_overlay(ConsentScreen.new()))


func _show_setup() -> void:
	flow = Flow.PROBLEM
	var page := SetupScreen.new()
	_open_overlay(page)
	page.play_offline.connect(_continue_offline)


## A calm screen that says what's wrong and exactly how to fix it.
func _show_problem(heading: String, lines: Array, can_continue: bool) -> void:
	flow = Flow.PROBLEM
	var root := _new_screen()
	_text(root, heading.to_upper(), 22, Color(0.95, 0.85, 0.7), 60, 40)
	var shown: Array = []
	for l in lines:
		if String(l) != "":
			shown.append(String(l))
	_text(root, "\n\n".join(shown), 13, Color(0.82, 0.8, 0.9), 110, 120)
	var buttons := VBoxContainer.new()
	buttons.position = Vector2(220, 245)
	buttons.size = Vector2(200, 100)
	buttons.add_theme_constant_override("separation", 6)
	root.add_child(buttons)
	buttons.add_child(_button("Try again", _show_title))
	if can_continue:
		buttons.add_child(_button("Play without the AI", _continue_offline))
	buttons.add_child(_button("Leave", func(): Brain.quit_game()))
	(buttons.get_child(0) as Button).grab_focus()


func _continue_offline() -> void:
	_offline_ok = true
	_show_title()


func _button(text: String, action: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.pressed.connect(_press_once.bind(b, action))
	return b


## Menu buttons fire once: a double click or a held key must not start two journeys.
func _press_once(b: Button, action: Callable) -> void:
	if not is_instance_valid(b) or b.disabled:
		return
	for sibling in b.get_parent().get_children():
		if sibling is Button:
			(sibling as Button).disabled = true
	action.call()


# ---------------------------------------------------------------------- narrator
## Speak a line with the narrator's voice. Returns the clip length (0 if voices are off).
func _narrate(text: String) -> float:
	var res := await Brain.post("/voice", {"text": text, "speaker": "narrator"}, 20.0)
	var path = res.get("path")
	if path == null or not FileAccess.file_exists(String(path)):
		return 0.0
	var stream := AudioStreamWAV.load_from_file(String(path))
	if stream == null:
		return 0.0
	_voice.stream = stream
	_voice.play()
	return stream.get_length()


# ---------------------------------------------------------------------- interview
func _begin_new() -> void:
	# First journey: show what the maze will know, and let the player switch sources off.
	if not Brain.health.get("consent_seen", false):
		var consent := ConsentScreen.new()
		consent.first_time = true
		var root := _new_screen()
		root.add_child(consent)
		await consent.done
		Brain.health["consent_seen"] = true
	var info := await Brain.get_json("/interview", 10.0)
	var answers := {}
	if info.get("ask", false):
		answers = await _interview(info.get("questions", []))
	_start_run(false, answers)


## Before the maze opens, it asks a few questions. Answers shape the whole story.
func _interview(questions: Array) -> Dictionary:
	flow = Flow.QUESTIONS
	var answers := {}
	for q in questions:
		var root := _new_screen()
		_text(root, "THE DOOR ASKS", 10, Color(0.55, 0.52, 0.65), 90)
		var question := _text(root, q["question"], 18, Color(0.92, 0.88, 1.0), 120, 60)
		var duration := await _narrate(q["question"])
		_type(question, maxf(20.0, String(q["question"]).length() / maxf(0.5, duration)) if duration > 0.0 else 30.0)
		var entry := LineEdit.new()
		entry.position = Vector2(140, 200)
		entry.size = Vector2(360, 30)
		entry.max_length = 160
		entry.placeholder_text = "Answer honestly, or leave it blank..."
		root.add_child(entry)
		_text(root, "Enter to answer  ·  it stays on this computer", 10, Color(0.5, 0.48, 0.6), 240)
		entry.grab_focus()
		var submitted = await entry.text_submitted
		var value := String(submitted).strip_edges()
		if value != "":
			answers[q["id"]] = value
	return answers


# ---------------------------------------------------------------------- loading + intro
func _start_run(resume: bool, interview: Dictionary = {}) -> void:
	flow = Flow.GENERATING
	var root := _new_screen()
	var line := _text(root, LOADING_LINES[0], 14, Color(0.8, 0.76, 0.92), 160, 40)
	var dots := _text(root, "", 14, Color(0.6, 0.58, 0.7), 200)
	var done := {"data": null}
	_fetch_run(resume, interview, done)  # runs in the background while the loading lines animate
	var i := 0
	var t := 0.0
	while done["data"] == null:
		await get_tree().create_timer(0.25).timeout
		if not is_instance_valid(line):
			return  # another screen took over
		t += 0.25
		dots.text = ".".repeat(int(t * 4) % 4)
		if fmod(t, 4.0) < 0.01:
			i += 1
			line.text = LOADING_LINES[i % LOADING_LINES.size()]
			_type(line, 60.0)
	var data: Dictionary = done["data"]
	if data.has("error"):
		_show_title()
		await get_tree().process_frame
		_on_status("Something went wrong: %s" % data["error"])
		return
	if not resume or data["state"]["visited"].size() <= 1:
		await _show_intro(data)
	_enter_world(data)


func _fetch_run(resume: bool, interview: Dictionary, holder: Dictionary) -> void:
	holder["data"] = await Brain.post("/run/new", {"resume": resume, "interview": interview}, 300.0)


func _show_intro(data: Dictionary) -> void:
	flow = Flow.INTRO
	await _show_dossier(data.get("dossier", []))
	var root := _new_screen()
	var title := _text(root, String(data["title"]).to_upper(), 26, Color(0.92, 0.88, 1.0), 70, 40)
	title.modulate.a = 0.0
	create_tween().tween_property(title, "modulate:a", 1.0, 2.0)
	await get_tree().create_timer(1.2).timeout
	if String(data.get("welcome", "")) != "":
		# before anything else: the day, the time, and something it shouldn't know
		var hello := _text(root, String(data["welcome"]), 13, Color(0.85, 0.55, 0.5), 108, 24)
		var said := await _narrate(String(data["welcome"]))
		await _type(hello, String(data["welcome"]).length() / (said * 0.95) if said > 0.5 else 30.0).finished
		await get_tree().create_timer(0.8).timeout
	var premise := _text(root, data["premise"], 14, Color(0.82, 0.8, 0.9), 140, 90)
	var spoken := await _narrate(String(data["premise"]))
	var cps := String(data["premise"]).length() / (spoken * 0.95) if spoken > 0.5 else 30.0
	await _type(premise, cps).finished
	var lost := _text(root, "You are looking for: " + String(data["lost_thing"]), 13, Color(1.0, 0.85, 0.6), 230, 40)
	await _type(lost, 30.0).finished
	_text(root, "[E] step inside", 11, Color(0.55, 0.52, 0.65), 300)
	await _wait_for_key()


func _enter_world(data: Dictionary) -> void:
	flow = Flow.PLAYING
	if is_instance_valid(_screen):
		_screen.queue_free()
	if is_instance_valid(_world):
		_world.queue_free()  # never two worlds at once
	_world = World.new()
	add_child(_world)
	_world.finished.connect(_show_ending)
	_world.quit_requested.connect(_show_title)
	_world.begin(data)
	# Your own songs take over from the theme if the brain can play them.
	var music_status: String = Brain.health.get("music", "")
	_fade_music(-80.0 if music_status.begins_with("Music on") else -18.0, 3.0)


# ---------------------------------------------------------------------- ending
func _show_ending(ending: Dictionary) -> void:
	flow = Flow.ENDING
	var root := _new_screen()
	_fade_music(-10.0, 4.0)
	var card: Dictionary = ending.get("card", {})
	card["ending_name"] = String(ending.get("name", ""))
	_ending_figures(root, card)
	var title := _text(root, String(ending.get("title", "The End")).to_upper(), 24, Color(0.95, 0.9, 1.0), 22, 40)
	title.modulate.a = 0.0
	create_tween().tween_property(title, "modulate:a", 1.0, 2.5)
	if String(ending.get("name", "")) != "":
		var named := _text(root, "Ending: %s" % ending["name"], 12, Style.AMBER, 58)
		named.modulate.a = 0.0
		create_tween().tween_property(named, "modulate:a", 1.0, 3.5)
	await get_tree().create_timer(2.0).timeout
	var body := _text(root, ending.get("ending", ""), 13, Color(0.85, 0.83, 0.92), 76, 186)
	var spoken := await _narrate(String(ending.get("ending", "")))
	var cps := String(ending.get("ending", "")).length() / (spoken * 0.95) if spoken > 0.5 else 25.0
	await _type(body, cps).finished
	if not is_instance_valid(root):
		return
	await get_tree().create_timer(2.0).timeout
	if not is_instance_valid(root):
		return
	var fade := create_tween()
	fade.tween_property(body, "modulate:a", 0.0, 1.0)
	await fade.finished
	await _roll_credits(root, card)
	if not is_instance_valid(root):
		return
	body.modulate.a = 1.0
	_ending_actions(root, card)


## The opening: a terminal reading your life, line by line, before the maze is built.
func _show_dossier(lines: Array) -> void:
	if lines.is_empty():
		return
	var root := _new_screen()
	var y := 40.0
	for line in lines:
		var l := Label.new()
		l.label_settings = Style.label_settings("ui", 12, Color(0.55, 0.95, 0.6), 500, 0)
		l.position = Vector2(60, y)
		l.size = Vector2(540, 20)
		root.add_child(l)
		var s := String(line)
		for i in s.length():
			if not is_instance_valid(l):
				return
			l.text = s.substr(0, i + 1) + "_"
			await get_tree().create_timer(0.012).timeout
		l.text = s
		_ui_sound("ui_move")
		y += 22.0
		await get_tree().create_timer(0.35).timeout
	await get_tree().create_timer(1.2).timeout


## Credits: your journey's cast, which is your own life. Any key skips.
func _roll_credits(root: Control, card: Dictionary) -> void:
	var lines: Array = ["MAZE OF ME", "", "starring"]
	lines.append(String(card.get("player_name", "you")) if String(card.get("player_name", "")) != "" else "you")
	var cast: Array = card.get("starring", [])
	if not cast.is_empty():
		lines += ["", "with"] + cast
	lines += ["", "and the Shadow", "", "music: your own songs", "made with Godot, Ollama and Kokoro"]
	var col := VBoxContainer.new()
	col.position = Vector2(120, 360)
	col.size = Vector2(400, 0)
	col.add_theme_constant_override("separation", 4)
	root.add_child(col)
	for line in lines:
		var big := String(line) == "MAZE OF ME"
		var l := Style.label(String(line), "maze", 22 if big else 14, Style.AMBER if big else Color(0.88, 0.85, 0.95),
			600 if big else 500)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		l.custom_minimum_size = Vector2(400, 0)
		col.add_child(l)
	await get_tree().process_frame
	var tw := create_tween()
	tw.tween_property(col, "position:y", -col.size.y - 20.0, 16.0)
	_waiting_key = true
	while tw.is_running() and _waiting_key and is_instance_valid(col):
		await get_tree().process_frame
	_waiting_key = false
	if is_instance_valid(col):
		col.queue_free()


## The three figures stand at the edge of the screen, lit warm or cold by how you treated them.
func _ending_figures(root: Control, card: Dictionary) -> void:
	var people: Array = card.get("characters", [])
	for i in people.size():
		var p: Dictionary = people[i]
		var trust := int(p.get("trust", 0))
		var holder := Node2D.new()
		holder.position = Vector2(110 + i * 210, 300)
		holder.scale = Vector2(2.2, 2.2)
		holder.modulate.a = 0.0
		var glow := TextureRect.new()
		glow.texture = Tiles.light_texture()
		glow.position = Vector2(-30, -46)
		glow.size = Vector2(60, 60)
		var col: Color = p.get("color", Color.WHITE)
		glow.modulate = (col.lerp(Style.AMBER, 0.5) if trust > 0 else col.lerp(Color(0.4, 0.6, 1.0), 0.6)) * Color(
			1, 1, 1, 0.35 + 0.1 * absf(trust))
		holder.add_child(glow)
		holder.add_child(Art.character(String(p.get("id", "child"))))  # drawn over its glow
		root.add_child(holder)
		create_tween().tween_property(holder, "modulate:a", 0.9, 3.0).set_delay(1.5 + i * 0.6)


## After the ending: save a memory card (private details off by default) or go back to the title.
func _ending_actions(root: Control, card: Dictionary) -> void:
	var journal := await Brain.get_json("/journal", 5.0)
	var endings: Array = journal.get("endings", [])
	var found := 0
	for e in endings:
		found += 1 if e.get("found", false) else 0
	card["endings_found"] = found
	card["endings_total"] = endings.size()
	if not is_instance_valid(root):
		return
	var row := HBoxContainer.new()
	row.position = Vector2(80, 308)
	row.size = Vector2(480, 26)
	row.add_theme_constant_override("separation", 10)
	root.add_child(row)
	var private := CheckBox.new()
	private.text = "Include personal details"
	private.tooltip_text = "Off: only the ending and symbols. On: names, memories and your portrait."
	var save := Button.new()
	save.text = "Save memory card"
	var back := Button.new()
	back.text = "Return to the title"
	for c in [save, private, back]:
		row.add_child(c)
	var saved := _text(root, "", 10, Color(0.6, 0.58, 0.7), 338, 20)
	save.pressed.connect(func():
		var path := await MemoryCard.save_card(self, card, private.button_pressed, MemoryCard.default_folder())
		if is_instance_valid(saved):
			saved.text = ("Saved to Pictures/Maze of Me (%s)." % path.get_file()) if path != "" else "Couldn't save the card.")
	back.pressed.connect(_show_title)
	save.grab_focus.call_deferred()


# ---------------------------------------------------------------------- automatic visual test
## MAZE_AUTOTEST=<folder>: walk through the game on its own and save screenshots there.
func _autotest(folder: String) -> void:
	DirAccess.make_dir_recursive_absolute(folder)
	var root := _new_screen()
	_status = _text(root, "autotest", 12, Color.WHITE, 168)
	if not await Brain.connect_brain():
		push_error("autotest: brain not reachable")
		get_tree().quit(1)
		return
	_show_title()
	await get_tree().create_timer(2.5).timeout
	await _shot(folder, "01_title")
	_open_settings()
	await get_tree().create_timer(1.5).timeout
	await _shot(folder, "01b_settings")
	for tabs in get_tree().root.find_children("*", "TabContainer", true, false):
		(tabs as TabContainer).current_tab = 2  # Display: the longest tab
	await get_tree().create_timer(0.5).timeout
	await _shot(folder, "01b2_settings_display")
	_open_overlay(ConsentScreen.new())
	await get_tree().create_timer(1.5).timeout
	await _shot(folder, "01c_data")
	_open_overlay(JournalScreen.new())
	await get_tree().create_timer(1.0).timeout
	await _shot(folder, "01d_journal")
	_open_overlay(CreditsScreen.new())
	await get_tree().create_timer(0.8).timeout
	await _shot(folder, "01e_credits")
	_open_overlay(SetupScreen.new())
	await get_tree().create_timer(2.0).timeout
	await _shot(folder, "01f_setup")
	var resume := OS.get_environment("MAZE_AUTOTEST_RESUME") != ""
	var data := await Brain.post("/run/new", {"resume": resume}, 300.0)
	if data.has("error"):
		push_error("autotest: " + String(data["error"]))
		get_tree().quit(1)
		return
	await _show_dossier(data.get("dossier", []).slice(0, 4))
	await _shot(folder, "01g_dossier")
	_enter_world(data)
	await get_tree().create_timer(3.0).timeout
	await _shot(folder, "02_start")
	var n := 3
	# the memory room of act I: pick the memory up
	var mem_room := ""
	for r in data["rooms"]:
		if r.get("memory") == "m1":
			mem_room = r["id"]
	await _world.debug_goto(mem_room)
	await get_tree().create_timer(1.5).timeout
	await _shot(folder, "%02d_memory_room" % n)
	n += 1
	for it in _world._interactables.duplicate():
		if it["type"] == "memory":
			await _world._interact(it)
	await get_tree().create_timer(2.5).timeout
	await _shot(folder, "%02d_memory_picked" % n)
	n += 1
	_world.ui._memory.visible = false
	_world.player.frozen = false
	# wake the cold flames (if this room hides a secret): walk the lantern to each one
	if not _world._cold_flames.is_empty():
		for f in _world._cold_flames.duplicate():
			_world.player.position = f["pos"]
			await get_tree().create_timer(0.4).timeout
		_world.player.position = Vector2(160, 104)
		await get_tree().create_timer(1.2).timeout
		await _shot(folder, "%02d_secret_revealed" % n)
		n += 1
	# back to the hub: the lock should glow now
	await _world.debug_goto("r0")
	await get_tree().create_timer(1.5).timeout
	await _shot(folder, "%02d_hub_lock_ready" % n)
	n += 1
	# the lantern reveals writing on the floor
	_world.player.position = Vector2(160, 98)
	await get_tree().create_timer(1.0).timeout
	await _shot(folder, "%02d_lantern_writing" % n)
	n += 1
	# open the lock (without answering): ordering locks show their numbered picks
	for it in _world._interactables.duplicate():
		if it["type"] == "lock":
			_world.player.position = (it["node"] as Node2D).position + Vector2(0, 14)
			await _world._interact(it)
			break
	await get_tree().create_timer(1.5).timeout
	if _world.ui._puzzle_mode == "order":
		_world.ui._on_puzzle_choice(2)
		_world.ui._on_puzzle_choice(0)
		await get_tree().create_timer(0.3).timeout
	await _shot(folder, "%02d_lock_question" % n)
	n += 1
	_world.ui._puzzle.visible = false
	_world.player.frozen = false
	_world._focus = {}
	# talk to the child (voiced)
	var child_room := ""
	for r in data["rooms"]:
		if r.get("character") == "child":
			child_room = r["id"]
	await _world.debug_goto(child_room)
	await get_tree().create_timer(1.0).timeout
	for it in _world._interactables:
		if it["type"] == "character":
			_world._interact(it)
			break
	await get_tree().create_timer(4.0).timeout
	await _shot(folder, "%02d_dialogue" % n)
	n += 1
	# say something: the reply should stream in, sentence by sentence, with voice
	var t0 := Time.get_ticks_msec()
	_world.ui._on_submit("Sorry I took so long. How do I get to the next room?")
	while _world.ui._reply_full == "" and Time.get_ticks_msec() - t0 < 30000:
		await get_tree().process_frame
	print("autotest: first sentence after %d ms" % (Time.get_ticks_msec() - t0))
	await get_tree().create_timer(4.0).timeout
	await _shot(folder, "%02d_reply_streamed" % n)
	n += 1
	_world.ui.close_dialogue()
	# low light: the Shadow hunts
	_world.light = 18.0
	_world._stalker_timer = 0.0
	await get_tree().create_timer(3.0).timeout
	await _shot(folder, "%02d_low_light_shadow" % n)
	n += 1
	_world.light = 90.0
	await _world.debug_goto("r9")
	await get_tree().create_timer(1.5).timeout
	await _shot(folder, "%02d_heart" % n)
	n += 1
	var song: AudioStreamPlayer = _world.sfx._songs[_world.sfx._song_index]
	print("autotest: song loaded %s, playing %s, bus %s" % [_world.sfx._song_path != "", song.playing, song.bus])
	_world._toggle_pause()
	await get_tree().create_timer(0.5).timeout
	await _shot(folder, "%02d_pause" % n)
	n += 1
	_world._toggle_pause()
	# every scene in this journey, photographed a few seconds in, then skipped
	var waits := {"search_bar": 3.0, "desktop": 7.0, "names": 6.0, "playlist": 3.0, "arcade": 4.0, "clock": 17.0,
		"chase": 3.0, "mirror": 9.0}
	for r in data["rooms"]:
		var sc = r.get("scene")
		if not (sc is Dictionary):
			continue
		var kind := String(sc.get("kind", ""))
		_world.light = 90.0
		var scene: MazeScene = await _world.debug_scene(String(r["id"]))
		await get_tree().create_timer(waits.get(kind, 3.0)).timeout
		await _shot(folder, "%02d_scene_%s" % [n, kind])
		n += 1
		if is_instance_valid(scene):
			scene.finish({"choice": 0})
			await get_tree().create_timer(1.5).timeout
		_world.ui.close_choice()
		_world.ui._memory.visible = false
		_world.player.frozen = false
	await _measure_performance(data)
	# the ending screen and memory cards (with a stand-in ending: nothing is written to your journal)
	var card := _world.card_info(null)
	_show_ending({"title": "The Long Way Home", "kind": "long_way", "name": "The Long Way Home", "card": card,
		"ending": "You walk out of the maze the way you came in, a little slower. The figures watch you go."})
	await get_tree().create_timer(12.0).timeout
	await _shot(folder, "%02d_ending" % n)
	n += 1
	for with_details in [false, true]:
		var path := await MemoryCard.save_card(self, card, with_details, folder)
		print("autotest: memory card ", path.get_file() if path != "" else "FAILED")
	print("autotest: done")
	Brain.quit_game()


## Average frame rate and the worst frame in a busy moment (the Shadow out), at each quality
## preset, with vsync off so the numbers aren't capped by the monitor.
func _measure_performance(data: Dictionary) -> void:
	var vsync := DisplayServer.window_get_vsync_mode()
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	for q in [0, 1, 2]:
		Prefs.quality_override = q
		_enter_world(data)
		await get_tree().create_timer(2.0).timeout
		_world.light = 18.0
		_world._stalker_timer = 0.0
		await get_tree().create_timer(1.5).timeout
		var frames := 0
		var worst := 0.0
		var start := Time.get_ticks_usec()
		var last := start
		while Time.get_ticks_usec() - start < 4_000_000:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			worst = maxf(worst, (now - last) / 1000.0)
			last = now
			frames += 1
		var secs := (Time.get_ticks_usec() - start) / 1_000_000.0
		print("autotest: fps %s avg %.0f, worst frame %.1f ms" % [["low", "medium", "high"][q], frames / secs,
			worst])
	Prefs.quality_override = -1
	DisplayServer.window_set_vsync_mode(vsync)


## The README tour (see showcase.gd). Demo mode only: the persona is fictional, so it's safe to share.
func _showcase(folder: String) -> void:
	var sc := Showcase.new(self, folder)
	if not await Brain.connect_brain():
		push_error("showcase: brain not reachable")
		get_tree().quit(1)
		return
	if not Brain.health.get("demo", false):
		push_error("showcase: the brain is not in demo mode; refusing to record real data")
		get_tree().quit(1)
		return
	_show_title()
	await sc.wait(1.0)
	await sc.record("title", 6.0)
	# a clean frame for the banner and the social preview: the maze and the name, nothing else
	for b in get_tree().root.find_children("*", "Button", true, false):
		(b as Button).visible = false
	for t in get_tree().root.find_children("*", "TitleScreen", true, false):
		(t as TitleScreen).set_status("")
	await sc.wait(0.6)
	await sc.record("title_clean", 1.0)
	var data := await Brain.post("/run/new", {"resume": false}, 300.0)
	if data.has("error"):
		push_error("showcase: " + String(data["error"]))
		get_tree().quit(1)
		return
	_show_dossier(data.get("dossier", []))
	await sc.record("dossier", 7.0)
	await sc.wait(1.5)
	_enter_world(data)
	await sc.wait(5.0)  # past the room's title card
	sc.wander([["move_left", 0.9], ["move_up", 0.6], ["move_right", 1.6], ["move_down", 0.8], ["move_left", 0.8]])
	await sc.record("room", 5.5)
	var order := ["desktop", "search_bar", "names", "playlist", "arcade", "clock", "chase", "mirror"]
	var rooms: Dictionary = {}
	for r in data["rooms"]:
		var s = r.get("scene")
		if s is Dictionary:
			rooms[String(s.get("kind", ""))] = String(r["id"])
	for kind in order:
		if not rooms.has(kind):
			continue
		_world.light = 90.0
		var scene: MazeScene = await _world.debug_scene(rooms[kind])
		match kind:
			"search_bar":
				await sc.wait(1.0)
				if is_instance_valid(scene):
					scene._field.text = "who am i"
					scene._suggest("who am i")
					scene._submit("who am i")
				await sc.record(kind, 5.0)
			"desktop":
				await sc.wait(1.0)
				await sc.record(kind, 7.0)
			"names":
				await sc.wait(2.0)
				await sc.record(kind, 6.0)
			"playlist":
				await sc.wait(1.6)
				sc.wander([["move_up", 0.5], ["move_left", 1.2], ["move_right", 2.0]])
				await sc.record(kind, 5.0)
			"arcade":
				await sc.wait(0.5)
				_autoplay_arcade(scene)
				await sc.record(kind, 9.0)
			"clock":
				await sc.wait(14.5)
				sc.wander([["move_right", 1.0], ["move_up", 0.7], ["move_left", 1.5]])
				await sc.record(kind, 6.0)
			"chase":
				await sc.wait(1.0)
				sc.wander([["move_left", 1.2], ["move_down", 0.8], ["move_right", 1.8], ["move_up", 0.8]])
				await sc.record(kind, 5.0)
			"mirror":
				await sc.wait(4.0)
				await sc.record(kind, 7.0)
		if is_instance_valid(scene):
			scene.finish({"choice": 0})
			await sc.wait(1.5)
		_world.ui.close_choice()
		_world.ui._memory.visible = false
		_world.player.frozen = false
	var card := _world.card_info(null)
	card["ending_name"] = "The Long Way Home"
	var j := await Brain.get_json("/journal", 5.0)
	card["endings_found"] = 1
	card["endings_total"] = (j.get("endings", []) as Array).size()
	await MemoryCard.save_card(self, card, true, folder)
	print("showcase: done")
	Brain.quit_game()


## The showcase plays the arcade for a few seconds (aiming at each figure), then ends the round.
func _autoplay_arcade(scene: MazeScene) -> void:
	var t := 0.0
	while t < 4.0 and is_instance_valid(scene):
		await get_tree().create_timer(0.35).timeout
		t += 0.35
		for target in scene._targets:
			if is_instance_valid(target):
				scene._cross.position = target.position + target.size / 2.0 - Vector2(7, 13)
				scene._shoot()
				break
	if is_instance_valid(scene) and not scene._over:
		scene._game_over()


func _shot(folder: String, label: String) -> void:
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	img.save_png(folder.path_join(label + ".png"))
	print("autotest: saved ", label)


## MAZE_MOCKUP=<folder> (with MAZE_ART=dungeon|interior|abstract): photograph the same rooms of
## the same journey, for comparing art directions side by side.
func _mockup(folder: String) -> void:
	DirAccess.make_dir_recursive_absolute(folder)
	if not await Brain.connect_brain():
		get_tree().quit(1)
		return
	var data := await Brain.post("/run/new", {"resume": true}, 300.0)
	_enter_world(data)
	await get_tree().create_timer(2.0).timeout
	var style := Art.style()
	var picks := [["hall", "r0"]]
	for r in data["rooms"]:
		if r.get("character") == "child":
			picks.append(["child", r["id"]])
		if r.get("memory") == "m1":
			picks.append(["memory", r["id"]])
	picks.append(["heart", "r9"])
	for pick in picks:
		await _world.debug_goto(pick[1])
		_world.ui.show_caption("")
		await get_tree().create_timer(3.2).timeout  # let the title card fade
		_world.player.position = Vector2(150, 112)
		await get_tree().create_timer(0.6).timeout
		await _shot(folder, "%s_%s" % [style, pick[0]])
	print("mockup: done")
	Brain.quit_game()
