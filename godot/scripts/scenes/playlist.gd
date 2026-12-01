extends MazeScene
## The Playlist Corridor (Act II memory room). Doors rise along the wall, each labelled with one
## of your songs, each whispering its title as you pass. One plays the song that followed you
## most this month: open that one. Wrong doors go dark and take some of your light.
## If an old favourite has faded from your listening, their door is here too, locked.

var _doors: Array = []  # [{node, index, it}]
var _whispered: Dictionary = {}


func begin() -> void:
	overlay_mode = false
	world.player.frozen = false
	world.clear_props()  # the room empties: only the doors are left
	var songs: Array = data.get("songs", [])
	var xs := [48.0, 104.0, 216.0, 272.0]
	for i in mini(songs.size(), xs.size()):
		_add_door(Vector2(xs[i], 62), String(songs[i]), i, false, i % 2 == 1)
	if String(data.get("faded", "")) != "":
		_add_door(Vector2(160, 62), String(data["faded"]), -1, true, false)
	world.ui.toast(String(data.get("hint", "")), Color(1.0, 0.85, 0.6))
	world.sfx.play("door", -6.0)


func _add_door(pos: Vector2, song: String, index: int, locked: bool, low: bool) -> void:
	var door := Node2D.new()
	door.position = pos
	var c := Color(0.6, 0.65, 0.9) if locked else Color(1.0, 0.82, 0.55)
	var frame := Line2D.new()
	frame.points = PackedVector2Array([Vector2(-9, 14), Vector2(-9, -14), Vector2(9, -14), Vector2(9, 14)])
	frame.width = 1.5
	frame.default_color = c
	var mat := CanvasItemMaterial.new()
	mat.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	frame.material = mat
	door.add_child(frame)
	var title := song.split(" - ")[-1] if " - " in song else song  # the song, not the artist
	if title.length() > 22:
		title = title.substr(0, 21) + "…"
	var label := Style.label(title + ("\n(locked)" if locked else ""), "hand", 7, c)
	label.label_settings.font_size = 7
	label.label_settings.outline_size = 2
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.size = Vector2(54, 20)
	label.position = Vector2(-27, 30 if low else 16)  # every other label lower, so they never touch
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.material = mat
	door.add_child(label)
	door.add_child(Tiles.light(c, 0.3, 0.5))
	door.modulate.a = 0.0
	world.add_to_room(door)
	create_tween().tween_property(door, "modulate:a", 1.0, 1.2)
	var prompt := ("[E] Try the locked door" if locked else "[E] Open: %s" % song)
	var it := {"type": "scene_door", "node": door, "label": prompt, "call": _open.bind(index, locked, song)}
	world._interactables.append(it)
	_doors.append({"node": door, "index": index, "it": it, "song": song})


func _process(_delta: float) -> void:
	if _done:
		return
	if world.room_id != room_id:
		abort()  # caught and carried away: the doors will rise again next time
		return
	for d in _doors:
		var node: Node2D = d["node"]
		if is_instance_valid(node) and not _whispered.has(d["song"]) and \
				world.player.position.distance_to(node.position) < 30.0:
			_whispered[d["song"]] = true
			speak(String(d["song"]), "whisper")


func _open(_it: Dictionary, index: int, locked: bool, song: String) -> void:
	world.player.frozen = false
	if locked:
		world.sfx.play("wrong", -8.0)
		world.ui.toast("You stopped coming here. It won't open for you now.", Color(0.6, 0.65, 0.9))
		return
	if index == int(data.get("answer", -1)):
		world.sfx.play("unlock", -2.0)
		world.impact(0.06, 0.5)
		for d in _doors:
			_remove(d)
		finish({"won": true})
		return
	world.sfx.play("wrong", -4.0)
	world.light = maxf(0.0, world.light - 15.0)
	world._shake = 0.4
	world.ui.toast("Not “%s”. It goes quiet." % song, Color(0.9, 0.55, 0.5))
	for d in _doors.duplicate():
		if d["index"] == index:
			_remove(d)
			_doors.erase(d)


func _remove(d: Dictionary) -> void:
	world._interactables.erase(d["it"])
	if world._focus == d["it"]:
		world._focus = {}
		world.ui.set_prompt("")
	var node: Node2D = d["node"]
	if is_instance_valid(node):
		var tw := node.create_tween()
		tw.tween_property(node, "modulate:a", 0.0, 0.6)
		tw.tween_callback(node.queue_free)
