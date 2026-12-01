class_name CreditsScreen
extends Control
## Credits, read from CREDITS.md so the screen and the file can never disagree.

signal closed


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var bg := ColorRect.new()
	bg.color = Style.INK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var heading := Style.label("CREDITS", "maze", 26, Color(0.95, 0.9, 1.0), 600)
	heading.position = Vector2(40, 14)
	add_child(heading)
	var text := RichTextLabel.new()
	text.bbcode_enabled = true
	text.position = Vector2(40, 56)
	text.size = Vector2(560, 260)
	text.add_theme_font_override("normal_font", Style.font("ui", 400))
	text.add_theme_font_override("bold_font", Style.font("ui", 700))
	text.add_theme_font_size_override("normal_font_size", Style.size(11))
	text.add_theme_font_size_override("bold_font_size", Style.size(13))
	text.add_theme_color_override("default_color", Style.TEXT)
	text.text = _from_markdown(_read())
	add_child(text)
	var back := Button.new()
	back.text = "Back"
	back.position = Vector2(500, 324)
	back.size = Vector2(100, 26)
	back.pressed.connect(func(): closed.emit())
	add_child(back)
	back.grab_focus.call_deferred()


func _read() -> String:
	var path := Brain.repo_root().path_join("CREDITS.md")
	return FileAccess.get_file_as_string(path) if FileAccess.file_exists(path) else "Maze of Me"


## Just enough Markdown: headings become bold lines, table rows become "a · b · c".
func _from_markdown(md: String) -> String:
	var out: Array = []
	var link := RegEx.create_from_string("\\[([^\\]]+)\\]\\([^)]+\\)")
	for raw in md.split("\n"):
		var line := link.sub(raw.strip_edges(), "$1", true).replace("`", "").replace("**", "")
		if line.begins_with("# "):
			continue
		if line.begins_with("## "):
			out.append("\n[b]%s[/b]" % line.substr(3))
		elif line.begins_with("|"):
			if line.contains("---") or line.begins_with("| Asset") or line.begins_with("| Font") \
					or line.begins_with("| Model"):
				continue
			var cells: Array = []
			for c in line.trim_prefix("|").trim_suffix("|").split("|"):
				if c.strip_edges() != "":
					cells.append(c.strip_edges())
			out.append(" · ".join(cells))
		elif line != "":
			out.append(line)
	return "\n".join(out)
