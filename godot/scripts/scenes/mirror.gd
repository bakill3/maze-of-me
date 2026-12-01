extends MazeScene
## The Mirror (the Heart, before the last choice). Your own face, wavering. Then everything you
## told the maze comes back to you: your answers at the door, and what you said to each figure.

const WAVE := """
shader_type canvas_item;
uniform float amount = 0.0;
void fragment() {
	vec2 uv = UV;
	uv.x += sin(uv.y * 40.0 + TIME * 3.0) * 0.012 * amount;
	uv.y += sin(uv.x * 25.0 - TIME * 2.0) * 0.006 * amount;
	vec4 c = texture(TEXTURE, uv);
	float lum = dot(c.rgb, vec3(0.299, 0.587, 0.114));
	COLOR = vec4(mix(c.rgb, vec3(lum) * vec3(0.8, 0.75, 1.0), 0.6), c.a);
}
"""


func begin() -> void:
	make_overlay(Color(0, 0, 0, 1))
	can_abort = false
	var face := Art.player_portrait()
	var mat := ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = WAVE
	mat.shader = sh
	if face:
		var pic := TextureRect.new()
		pic.texture = face
		pic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		pic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		pic.position = Vector2(250, 20)
		pic.size = Vector2(140, 140)
		pic.material = mat
		root.add_child(pic)
	var oval := Line2D.new()
	var pts := PackedVector2Array()
	for k in 41:
		pts.append(Vector2(320, 90) + Vector2(cos(k * TAU / 40.0) * 80.0, sin(k * TAU / 40.0) * 86.0))
	oval.points = pts
	oval.width = 2.0
	oval.default_color = Color(1.0, 0.7, 0.75, 0.8)
	root.add_child(oval)
	create_tween().tween_method(func(v: float): mat.set_shader_parameter("amount", v), 0.0, 1.0, 8.0)
	_recite()


func _lines() -> Array:
	var out: Array = []
	var said: Array = data.get("said", [])
	for s in said:
		out.append("You told the door: “%s”." % s)
	var choices: Dictionary = world.run.get("choices", {})
	var who := {"search_bar": "child", "names": "archivist", "arcade": "shadow"}
	for kind in choices:
		var cid: String = who.get(kind, "")
		var name := String(world.run["characters"].get(cid, {}).get("name", "them")) if cid != "" else "them"
		out.append("You told %s: “%s”." % [name, choices[kind].get("answer", "")])
	if out.is_empty():
		out.append("You never told the maze anything. It learned anyway.")
	return out


func _recite() -> void:
	await get_tree().create_timer(2.0).timeout
	var y := 186.0
	for line in _lines():
		if _done:
			return
		var l := text(root, String(line), "maze", 15, Color(0.92, 0.86, 1.0), Vector2(0, y))
		l.modulate.a = 0.0
		create_tween().tween_property(l, "modulate:a", 1.0, 1.0)
		speak(String(line), "narrator")
		y += 26.0
		await get_tree().create_timer(3.2).timeout
	var last := text(root, "Now choose.", "maze", 18, Color(1.0, 0.7, 0.75), Vector2(0, maxf(y + 6.0, 300.0)))
	last.modulate.a = 0.0
	create_tween().tween_property(last, "modulate:a", 1.0, 1.0)
	await get_tree().create_timer(2.5).timeout
	finish({})
