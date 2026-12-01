extends MazeScene
## The Search Bar (Act I, the Child). Type anything: it autocompletes with your real searches,
## the night ones first. On the second try it starts typing by itself.

var _field: LineEdit
var _list: VBoxContainer
var _status: Label
var _rounds := 0


func begin() -> void:
	make_overlay()
	text(root, "Type anything. I'll find it for you.", "maze", 17, Color(0.92, 0.86, 1.0), Vector2(0, 46))
	speak("Type anything. I'll find it for you.", "child")
	_field = LineEdit.new()
	_field.placeholder_text = "Search"
	_field.position = Vector2(120, 100)
	_field.size = Vector2(400, 30)
	root.add_child(_field)
	_list = VBoxContainer.new()
	_list.position = Vector2(126, 136)
	_list.size = Vector2(390, 100)
	_list.add_theme_constant_override("separation", 2)
	root.add_child(_list)
	_status = text(root, "", "ui", 13, Color(0.9, 0.55, 0.5), Vector2(0, 236))
	_field.text_changed.connect(_suggest)
	_field.text_submitted.connect(_submit)
	_suggest("")
	_field.grab_focus.call_deferred()


func _searches() -> Array:
	return data.get("searches", [])


func _night() -> Array:
	var n: Array = data.get("night", [])
	return n if not n.is_empty() else _searches()


func _suggest(typed: String) -> void:
	for c in _list.get_children():
		c.queue_free()
	var low := typed.to_lower()
	var shown: Array = []
	for q in _searches():
		if low != "" and String(q).to_lower().begins_with(low):
			shown.append(q)
	for q in _night() + _searches():
		if not shown.has(q):
			shown.append(q)
	for q in shown.slice(0, 5):
		var l := Style.label("›   " + String(q), "ui", 12, Color(0.75, 0.72, 0.85))
		_list.add_child(l)


func _submit(typed: String) -> void:
	_rounds += 1
	var night := _night()
	var meant := String(night[(_rounds - 1) % night.size()])
	var said := typed.strip_edges() if typed.strip_edges() != "" else "..."
	_status.text = "No results for “%s”.\nDid you mean: %s?" % [said, meant]
	speak(meant, "whisper")
	_field.text = ""
	if _rounds == 2:
		# it types the next one by itself
		_field.editable = false
		await get_tree().create_timer(1.6).timeout
		var next := String(night[_rounds % night.size()])
		for i in next.length():
			if _done:
				return
			_field.text = next.substr(0, i + 1)
			_suggest(_field.text)
			await get_tree().create_timer(0.07).timeout
		await get_tree().create_timer(0.6).timeout
		_submit(_field.text)
		return
	if _rounds >= 3:
		_field.editable = false
		_list.visible = false
		await get_tree().create_timer(2.2).timeout
		if _done:
			return
		var i := await ask(String(data.get("question", "")), data.get("options", []), String(data.get("speaker", "")))
		finish({"choice": i})
		return
	_field.grab_focus()
