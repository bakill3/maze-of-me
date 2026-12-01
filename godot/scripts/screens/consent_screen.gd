class_name ConsentScreen
extends Control
## "What the maze knows": every source, what it reads in plain words, a switch for each,
## and a way to forget everything. Shown before the first journey and from Settings.

signal done

const NAMES := {"google": "Google", "spotify": "Spotify", "browser": "Browser history", "games": "Games",
	"interview": "The door's questions"}

var first_time := false
var _list: VBoxContainer
var _sources: Dictionary = {}


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := ColorRect.new()
	bg.color = Style.INK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var heading := Style.label("WHAT THE MAZE KNOWS", "maze", 24, Color(0.95, 0.9, 1.0), 600)
	heading.position = Vector2(40, 12)
	add_child(heading)
	var intro := Style.label("Everything below stays on this computer. The AI runs here too. Switch off anything "
		+ "you'd rather the maze didn't use.", "ui", 11, Style.DIM)
	intro.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	intro.position = Vector2(40, 44)
	intro.size = Vector2(560, 30)
	add_child(intro)

	var scroll := ScrollContainer.new()
	scroll.position = Vector2(40, 78)
	scroll.size = Vector2(560, 236)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	add_child(scroll)
	_list = VBoxContainer.new()
	_list.custom_minimum_size = Vector2(548, 0)
	_list.add_theme_constant_override("separation", 8)
	scroll.add_child(_list)

	var go := Button.new()
	go.text = "Continue" if first_time else "Back"
	go.position = Vector2(470, 324)
	go.size = Vector2(130, 26)
	go.pressed.connect(_finish)
	add_child(go)
	var forget := Button.new()
	forget.text = "Forget everything..."
	forget.position = Vector2(40, 324)
	forget.size = Vector2(160, 26)
	forget.pressed.connect(_confirm_forget)
	add_child(forget)
	go.grab_focus.call_deferred()
	_load()


func _load() -> void:
	var res := await Brain.get_json("/sources", 5.0)
	if not is_instance_valid(_list):
		return
	for c in _list.get_children():
		c.queue_free()
	if res.has("error"):
		_list.add_child(Style.label("The brain isn't answering, so sources can't be shown right now.", "ui", 12,
			Style.bad()))
		return
	_sources = res
	for key in NAMES:
		if not res.has(key):
			continue
		var info: Dictionary = res[key]
		var card := PanelContainer.new()
		var box := VBoxContainer.new()
		box.add_theme_constant_override("separation", 2)
		card.add_child(box)
		var top := HBoxContainer.new()
		var toggle := CheckButton.new()
		toggle.text = NAMES[key]
		toggle.button_pressed = bool(info["enabled"])
		toggle.toggled.connect(_toggle.bind(key))
		toggle.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		top.add_child(toggle)
		var status := "connected" if info["has_data"] else "not connected"
		top.add_child(Style.label(status, "ui", 10, Style.good() if info["has_data"] else Style.DIM))
		box.add_child(top)
		var reads := Style.label(String(info["reads"]), "ui", 10, Style.DIM)
		reads.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		reads.custom_minimum_size = Vector2(520, 0)
		box.add_child(reads)
		_list.add_child(card)


func _toggle(on: bool, key: String) -> void:
	Brain.post("/settings", {"sources": {key: on}})


func _finish() -> void:
	if first_time:
		await Brain.post("/settings", {"consent_seen": true})
	done.emit()


func _confirm_forget() -> void:
	var dialog := ConfirmationDialog.new()
	dialog.title = "Forget everything?"
	dialog.dialog_text = ("This deletes, from this computer: your profile, your saved logins, your portrait, "
		+ "your journeys and journal, and the music cache.\nIt can't be undone.")
	dialog.ok_button_text = "Yes, forget everything"
	dialog.cancel_button_text = "Keep it"
	dialog.theme = Style.make_theme()
	add_child(dialog)
	dialog.confirmed.connect(_forget)
	dialog.popup_centered(Vector2i(420, 160))


func _forget() -> void:
	var res := await Brain.post("/forget", {"confirm": "forget everything"}, 20.0)
	for c in _list.get_children():
		c.queue_free()
	if res.has("error"):
		_list.add_child(Style.label("Couldn't forget: " + String(res["error"]), "ui", 12, Style.bad()))
		return
	var done_label := Style.label("Done. Everything this game kept about you on this computer is gone.\n\n"
		+ "To fully disconnect your accounts, also remove the game's access here:", "ui", 12, Style.TEXT)
	done_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	done_label.custom_minimum_size = Vector2(520, 0)
	_list.add_child(done_label)
	var links: Dictionary = res.get("revoke", {})
	for name in links:
		var b := Button.new()
		b.text = "Open %s account settings" % String(name).capitalize()
		b.pressed.connect(func(): OS.shell_open(String(links[name])))
		_list.add_child(b)
