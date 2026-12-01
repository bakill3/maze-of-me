class_name MemoryCard
extends Control
## A shareable picture of a finished journey. By default it shows nothing personal: the named
## ending, how many truths and secrets, who came to trust you (as symbols). "Include personal
## details" adds the journey's name, the characters' names, what you carried out and left
## behind, and your portrait. Saved as a PNG; nothing is ever uploaded.

const SIZE := Vector2i(800, 450)

var info: Dictionary = {}
var details := false


func _ready() -> void:
	size = Vector2(SIZE)
	var bg := ColorRect.new()
	bg.color = Color(0.03, 0.025, 0.05)
	bg.size = size
	add_child(bg)
	var glow := TextureRect.new()  # a lantern glow behind everything
	glow.texture = Tiles.light_texture()
	glow.position = Vector2(150, -160)
	glow.size = Vector2(500, 500)
	glow.modulate = Color(1.0, 0.75, 0.45, 0.22)
	add_child(glow)
	_frame()
	_label("MAZE OF ME", "maze", 30, Color(0.95, 0.9, 1.0), Vector2(0, 26), 600)
	_label("a maze built from your own life", "maze", 14, Color(0.6, 0.57, 0.7), Vector2(0, 66))
	var ending := String(info.get("ending_name", "")) if info.get("ending_name", "") != "" else "An ending"
	_label("Ending: " + ending, "maze", 26, Style.AMBER, Vector2(0, 120), 600)
	if details and String(info.get("title", "")) != "":
		_label("“%s”" % info["title"], "maze", 18, Color(0.85, 0.82, 0.95), Vector2(0, 158))
	var stats := "truths known %d/%d   ·   secrets %d/3" % [int(info.get("truths", 0)),
		int(info.get("truths_total", 3)), int(info.get("secrets", 0))]
	if int(info.get("endings_total", 0)) > 0:
		stats += "   ·   endings found %d/%d" % [int(info.get("endings_found", 0)), int(info["endings_total"])]
	_label(stats, "ui", 14, Color(0.78, 0.76, 0.86), Vector2(0, 196))
	_characters()
	if details:
		var kept: Array = info.get("kept", [])
		var line := "Carried out: " + (", ".join(kept) if not kept.is_empty() else "nothing")
		if String(info.get("left", "")) != "":
			line += "      Left behind: " + String(info["left"])
		_label(line, "ui", 13, Color(0.8, 0.78, 0.88), Vector2(0, 352))
		var face := Art.player_portrait()
		if face:
			var pic := TextureRect.new()
			pic.texture = face
			pic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
			pic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
			pic.position = Vector2(34, 30)
			pic.size = Vector2(64, 64)
			pic.modulate = Color(0.85, 0.8, 1.0)
			add_child(pic)
	_label(String(info.get("date", "")), "ui", 12, Color(0.5, 0.48, 0.6), Vector2(0, 410))


func _frame() -> void:
	var line := Line2D.new()
	line.points = PackedVector2Array([Vector2(14, 14), Vector2(786, 14), Vector2(786, 436), Vector2(14, 436),
		Vector2(14, 14)])
	line.width = 1.0
	line.default_color = Color(1.0, 0.8, 0.5, 0.45)
	add_child(line)


func _label(text: String, kind: String, px: int, color: Color, pos: Vector2, weight: int = 500) -> void:
	var l := Label.new()
	l.text = text
	l.label_settings = Style.label_settings(kind, px, color, weight, 0)
	l.label_settings.font_size = px  # the card ignores the text-size setting: it's an image
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.position = pos + Vector2(40, 0)
	l.size = Vector2(720, 40)
	add_child(l)


## The three figures as glowing marks: warm if they came to trust you, cold if not.
func _characters() -> void:
	var people: Array = info.get("characters", [])
	for i in people.size():
		var p: Dictionary = people[i]
		var x := 250.0 + i * 150.0
		var trust := int(p.get("trust", 0))
		var col: Color = p.get("color", Color.WHITE)
		var tone := col.lerp(Style.AMBER, 0.5) if trust > 0 else (col.lerp(Color(0.4, 0.6, 1.0), 0.6) if trust < 0
			else col.darkened(0.2))
		var ring := Line2D.new()
		var pts := PackedVector2Array()
		for k in 33:
			pts.append(Vector2(x, 270) + Vector2.from_angle(k * TAU / 32.0) * 26.0)
		ring.points = pts
		ring.width = 2.0
		ring.default_color = tone
		add_child(ring)
		var mark := Label.new()
		mark.text = "♥" if trust > 0 else ("✕" if trust < 0 else "·")
		mark.label_settings = Style.label_settings("ui", 22, tone, 600, 0)
		mark.label_settings.font_size = 22
		mark.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		mark.position = Vector2(x - 30, 254)
		mark.size = Vector2(60, 32)
		add_child(mark)
		if details:
			var who := Label.new()
			who.text = String(p.get("name", ""))
			who.label_settings = Style.label_settings("maze", 13, Color(0.82, 0.8, 0.9), 500, 0)
			who.label_settings.font_size = 13
			who.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			who.position = Vector2(x - 70, 302)
			who.size = Vector2(140, 20)
			add_child(who)


## Render a card off-screen and save it as a PNG in `folder`. Returns the file path ("" on failure).
static func save_card(host: Node, card_info: Dictionary, with_details: bool, folder: String) -> String:
	var vp := SubViewport.new()
	vp.size = SIZE
	vp.transparent_bg = false
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	var card := MemoryCard.new()
	card.info = card_info
	card.details = with_details
	vp.add_child(card)
	host.add_child(vp)
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	var img := vp.get_texture().get_image()
	vp.queue_free()
	if img == null:
		return ""
	DirAccess.make_dir_recursive_absolute(folder)
	var stamp := Time.get_datetime_string_from_system().replace(":", "-").replace("T", "_")
	var path := folder.path_join("memory-card-%s%s.png" % [stamp, "-details" if with_details else ""])
	return path if img.save_png(path) == OK else ""


## Where cards go: your Pictures folder, in "Maze of Me".
static func default_folder() -> String:
	return OS.get_system_dir(OS.SYSTEM_DIR_PICTURES).path_join("Maze of Me")
