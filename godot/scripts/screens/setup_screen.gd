class_name SetupScreen
extends Control
## First run: get the story model and the voices ready, with progress bars, without a terminal.
## The model comes through the local Ollama (it downloads from its own library); the voices from
## the voice model's release page. Both happen only when you press the button.

signal closed
signal play_offline

var _ai_text: Label
var _ai_button: Button
var _ai_bar: ProgressBar
var _voice_text: Label
var _voice_button: Button
var _voice_bar: ProgressBar
var _continue: Button
var _status: Dictionary = {}
var _poll := 0.0
var _busy := false


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := ColorRect.new()
	bg.color = Style.INK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var heading := Style.label("SETTING UP THE MAZE", "maze", 24, Color(0.95, 0.9, 1.0), 600)
	heading.position = Vector2(40, 16)
	add_child(heading)
	var intro := Style.label("Everything runs on this computer. Two things are needed once: a story model "
		+ "(through Ollama) and the voices.", "ui", 11, Style.DIM)
	intro.position = Vector2(40, 52)
	intro.size = Vector2(560, 30)
	intro.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(intro)

	add_child(_section_title("The story model", 92))
	_ai_text = _line(112)
	_ai_bar = _bar(150)
	_ai_button = _action_button(166)
	add_child(_section_title("Voices", 200))
	_voice_text = _line(220)
	_voice_bar = _bar(244)
	_voice_button = _action_button(260)

	var row := HBoxContainer.new()
	row.position = Vector2(40, 318)
	row.add_theme_constant_override("separation", 10)
	add_child(row)
	_continue = Button.new()
	_continue.text = "Continue"
	_continue.disabled = true
	_continue.pressed.connect(func(): closed.emit())
	row.add_child(_continue)
	var offline := Button.new()
	offline.text = "Play without the AI"
	offline.pressed.connect(func(): play_offline.emit())
	row.add_child(offline)
	var leave := Button.new()
	leave.text = "Leave"
	leave.pressed.connect(func(): Brain.quit_game())
	row.add_child(leave)
	offline.grab_focus.call_deferred()
	_refresh()


func _section_title(text: String, y: float) -> Label:
	var l := Style.label(text, "maze", 16, Style.AMBER, 600)
	l.position = Vector2(40, y)
	return l


func _line(y: float) -> Label:
	var l := Style.label("Checking...", "ui", 12, Style.TEXT)
	l.position = Vector2(40, y)
	l.size = Vector2(560, 36)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(l)
	return l


func _bar(y: float) -> ProgressBar:
	var b := ProgressBar.new()
	b.position = Vector2(40, y)
	b.size = Vector2(400, 10)
	b.max_value = 1.0
	b.show_percentage = false
	b.visible = false
	add_child(b)
	return b


func _action_button(y: float) -> Button:
	var b := Button.new()
	b.position = Vector2(40, y)
	b.size = Vector2(240, 24)
	b.visible = false
	b.pressed.connect(_on_action.bind(b))
	add_child(b)
	return b


func _process(delta: float) -> void:
	_poll -= delta
	if _poll <= 0.0:
		_poll = 0.6
		_refresh()


func _refresh() -> void:
	if _busy:
		return
	_busy = true
	var s := await Brain.get_json("/setup", 4.0)
	_busy = false
	if not is_instance_valid(self) or s.has("error"):
		return
	_status = s
	_show_ai()
	_show_voices()


func _show_ai() -> void:
	var ai: Dictionary = _status.get("ai", {})
	var pull: Dictionary = _status.get("pull", {})
	var model := String(_status.get("recommended", "gemma3:4b"))
	_ai_bar.visible = false
	_ai_button.visible = true
	_ai_button.disabled = false
	match String(ai.get("state", "")):
		"ready":
			_ai_text.text = "Ready: %s." % ai.get("model", "")
			_ai_button.visible = false
			if _continue.disabled:
				_continue.disabled = false
				_continue.grab_focus()  # everything needed is here: Continue is the obvious next step
		"not_running":
			_ai_text.text = "Ollama isn't installed or isn't running. Install it, start it, and this screen " \
				+ "will notice by itself."
			_ai_button.text = "Open ollama.com"
			_ai_button.set_meta("action", "open_ollama")
		_:
			if pull.get("state") == "pulling":
				_ai_text.text = "Downloading %s: %d%%  (%s)" % [pull.get("model", ""), int(float(pull.get("progress",
					0)) * 100), pull.get("status", "")]
				_ai_bar.visible = true
				_ai_bar.value = float(pull.get("progress", 0))
				_ai_button.visible = false
			else:
				var vram = _status.get("vram_gb")
				var why := (" Your graphics card has %.0f GB." % float(vram)) if vram != null else ""
				_ai_text.text = "Ollama is ready. For this computer: %s, about %.1f GB.%s" % [model,
					float(_status.get("size_gb", 0)), why]
				if pull.get("state") == "failed":
					_ai_text.text = "The download stopped (%s). Check your connection and try again." % pull.get(
						"status", "")
				_ai_button.text = "Download %s" % model
				_ai_button.set_meta("action", "pull")


func _show_voices() -> void:
	var v: Dictionary = _status.get("voices", {})
	_voice_bar.visible = false
	_voice_button.visible = false
	match String(v.get("state", "")):
		"ready":
			_voice_text.text = "Ready."
		"downloading":
			_voice_text.text = "Downloading voices: %d%%" % int(float(v.get("progress", 0)) * 100)
			_voice_bar.visible = true
			_voice_bar.value = float(v.get("progress", 0))
		"loading":
			_voice_text.text = "Loading voices..."
		"off":
			_voice_text.text = "Voices are switched off."
		_:
			var failed := String(v.get("state", "")) == "failed"
			_voice_text.text = String(v.get("status", "")) if failed else \
				"About 350 MB, for the narrator and every character. Optional: the game works without them."
			_voice_button.text = "Try again" if failed else "Download voices"
			_voice_button.visible = true


func _on_action(b: Button) -> void:
	if b == _voice_button:
		b.disabled = true
		await Brain.post("/setup/voices", {}, 10.0)
		return
	match String(b.get_meta("action", "")):
		"open_ollama":
			OS.shell_open("https://ollama.com/download")
		"pull":
			b.disabled = true
			await Brain.post("/setup/pull", {"model": String(_status.get("recommended", "gemma3:4b"))}, 10.0)
	_poll = 0.0
