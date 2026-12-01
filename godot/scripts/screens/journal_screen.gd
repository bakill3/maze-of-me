class_name JournalScreen
extends Control
## Every finished journey: its name, its ending, what you kept and left, who trusted you.

signal closed


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := ColorRect.new()
	bg.color = Style.INK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var face := Art.player_portrait()
	if face:
		var cover := TextureRect.new()
		cover.texture = face
		cover.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		cover.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		cover.position = Vector2(40, 12)
		cover.size = Vector2(36, 36)
		cover.modulate = Color(0.85, 0.8, 1.0)
		add_child(cover)
	var heading := Style.label("JOURNAL", "maze", 26, Color(0.95, 0.9, 1.0), 600)
	heading.position = Vector2(86, 14)
	add_child(heading)
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(40, 58)
	scroll.size = Vector2(560, 258)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	add_child(scroll)
	var list := VBoxContainer.new()
	list.custom_minimum_size = Vector2(548, 0)
	list.add_theme_constant_override("separation", 8)
	scroll.add_child(list)
	var back := Button.new()
	back.text = "Back"
	back.position = Vector2(500, 324)
	back.size = Vector2(100, 26)
	back.pressed.connect(func(): closed.emit())
	add_child(back)
	back.grab_focus.call_deferred()
	_fill(list)


func _fill(list: VBoxContainer) -> void:
	var res := await Brain.get_json("/journal", 5.0)
	if not is_instance_valid(list):
		return
	var runs: Array = res.get("runs", [])
	var named: Array = res.get("endings", [])
	if not named.is_empty():
		var found := 0
		for e in named:
			found += 1 if e.get("found", false) else 0
		list.add_child(Style.label("Endings found: %d of %d" % [found, named.size()], "maze", 16, Style.AMBER, 600))
		var row := HFlowContainer.new()
		row.add_theme_constant_override("h_separation", 14)
		for e in named:
			var got: bool = e.get("found", false)
			var l := Style.label(String(e["name"]) if got else "? ? ?", "ui", 11, Style.TEXT if got else Style.DIM)
			l.tooltip_text = String(e.get("hint", "")) if got else ""
			row.add_child(l)
		list.add_child(row)
	if runs.is_empty():
		list.add_child(Style.label("No journeys finished yet. The first page is waiting.", "hand", 20, Style.DIM))
		return
	list.add_child(Style.label("%d journeys" % runs.size(), "ui", 11, Style.DIM))
	runs.reverse()
	for r in runs:
		var card := PanelContainer.new()
		var box := VBoxContainer.new()
		box.add_theme_constant_override("separation", 2)
		card.add_child(box)
		box.add_child(Style.label(String(r.get("title", "?")), "maze", 18, Style.AMBER, 600))
		var ending_line := String(r.get("ending", ""))
		if String(r.get("ending_name", "")) != "":
			ending_line = "%s (%s)" % [r["ending_name"], ending_line]
		box.add_child(Style.label("%s  ·  ending: %s" % [r.get("date", ""), ending_line], "ui", 11, Style.DIM))
		var kept: Array = r.get("kept", [])
		var line := "Carried out: " + (", ".join(kept) if not kept.is_empty() else "nothing")
		if String(r.get("left_behind", "")) != "":
			line += "   ·   Left behind: " + String(r["left_behind"])
		var memories := Style.label(line, "ui", 11, Style.TEXT)
		memories.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		memories.custom_minimum_size = Vector2(520, 0)
		box.add_child(memories)
		var people: Array = []
		var characters: Dictionary = r.get("characters", {})
		for name in characters:
			var t := int(characters[name])
			people.append("%s %s" % [name, "♥" if t > 0 else ("✕" if t < 0 else "·")])
		box.add_child(Style.label("  ".join(people) + "   ·   truths known: %d/%d   ·   secrets: %d/3" % [
			int(r.get("truths_known", 0)), int(r.get("truths_total", 0)), int(r.get("secrets", 0))], "ui", 11,
			Style.DIM))
		list.add_child(card)
