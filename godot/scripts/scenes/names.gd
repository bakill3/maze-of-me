extends MazeScene
## The Door of Names (Act II, the Archivist). Your contacts' names, carved into a door frame one
## by one and whispered. Neutral and patient: never a word about them, only that they're there.
## Close the door whenever you like.

var _carved := 0
var _stop := false


func begin() -> void:
	make_overlay()
	var count := int(data.get("count", 0))
	text(root, "%d names. I carve every one you stop saying." % count, "maze", 16, Color(0.92, 0.86, 1.0),
		Vector2(0, 18))
	speak("%d names. I carve every one you stop saying." % count, "archivist")
	var frame := Line2D.new()  # the door
	frame.points = PackedVector2Array([Vector2(270, 300), Vector2(270, 70), Vector2(370, 70), Vector2(370, 300)])
	frame.width = 2.0
	frame.default_color = Color(0.85, 0.7, 0.5, 0.8)
	root.add_child(frame)
	var close := Button.new()
	close.text = "Close the door"
	close.position = Vector2(255, 316)
	close.size = Vector2(130, 26)
	close.pressed.connect(func(): _stop = true)
	root.add_child(close)
	close.grab_focus.call_deferred()
	_carve()


func _carve() -> void:
	var names: Array = data.get("names", [])
	await get_tree().create_timer(2.0).timeout
	for i in names.size():
		if _stop or _done:
			break
		var left := i % 2 == 0
		var l := text(root, String(names[i]), "hand", 15, Color(0.95, 0.85, 0.7), Vector2(
			150 if left else 380, 78 + (i / 2) * 30), 110, false)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT if left else HORIZONTAL_ALIGNMENT_LEFT
		l.modulate.a = 0.0
		create_tween().tween_property(l, "modulate:a", 1.0, 0.6)
		world.sfx.play("blip_low", -14.0, 0.3)
		if i < 6:
			speak(String(names[i]), "whisper")
		_carved += 1
		for k in 14:  # about 1.4 s, but stop at once if asked
			if _stop or _done:
				break
			await get_tree().create_timer(0.1).timeout
	if _done:
		return
	await get_tree().create_timer(0.8).timeout
	var i := await ask(String(data.get("question", "")), data.get("options", []), String(data.get("speaker", "")))
	finish({"choice": i, "carved": _carved})
