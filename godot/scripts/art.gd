class_name Art
extends RefCounted
## Picks the best art available: the animated 0x72 dungeon pack (assets/dungeon/frames/) when present,
## otherwise the 1-bit Kenney tiles. Everything that draws goes through here.

const FRAMES_DIR := "res://assets/dungeon/frames/"
const FPS := 8.0

# Which 0x72 creature plays each role, in order of preference.
const ROLE_SPRITES := {
	"player": ["knight_m", "elf_m", "wizzard_m"],
	"child": ["elf_f", "angel", "knight_f"],
	"archivist": ["wizzard_f", "orc_shaman", "dwarf_f"],
	"shadow": ["necromancer", "big_demon", "chort"],
}
const ROLE_TINTS := {
	"player": Color(1, 1, 1),
	"child": Color(1.0, 0.95, 0.8),
	"archivist": Color(0.85, 1.0, 0.97),
	"shadow": Color(0.45, 0.3, 0.75, 0.9),
}

static var _files: Dictionary = {}  # basename -> path
static var _scanned := false
static var _frames_cache: Dictionary = {}
static var _portrait: Texture2D
static var _portrait_loaded := false


static func _scan() -> void:
	if _scanned:
		return
	_scanned = true
	var dir := DirAccess.open(FRAMES_DIR)
	if dir == null:
		return
	for f in dir.get_files():
		# exported builds list "x.png.import"; the editor lists "x.png"
		var base := f.trim_suffix(".import")
		if base.ends_with(".png"):
			_files[base.trim_suffix(".png")] = FRAMES_DIR + base


## Which art direction is in use: "dungeon", "interior" or "abstract".
## MAZE_ART overrides (used for side-by-side comparisons); otherwise the player's setting.
static func style() -> String:
	var forced := OS.get_environment("MAZE_ART")
	if forced in ["dungeon", "interior", "abstract"]:
		return forced
	var chosen := String(Prefs.get_value("art_style", ""))
	if chosen in ["interior", "abstract"] or (chosen == "dungeon" and has_dungeon()):
		return chosen
	return "abstract"  # the chosen direction: light and silhouette


static func has_dungeon() -> bool:
	_scan()
	return not _files.is_empty()


static func tex(name: String) -> Texture2D:
	_scan()
	if _files.has(name):
		return load(_files[name])
	return null


static func has(name: String) -> bool:
	_scan()
	return _files.has(name)


static func _sequence(prefix: String) -> Array:
	var out: Array = []
	for i in 12:
		var key := "%s%d" % [prefix, i]
		if not _files.has(key):
			break
		out.append(load(_files[key]))
	return out


## SpriteFrames with "idle" and "run" for a 0x72 creature, or null if missing.
static func frames(creature: String) -> SpriteFrames:
	_scan()
	if _frames_cache.has(creature):
		return _frames_cache[creature]
	var idle := _sequence(creature + "_idle_anim_f")
	if idle.is_empty():
		idle = _sequence(creature + "_anim_f")
	if idle.is_empty():
		_frames_cache[creature] = null
		return null
	var run := _sequence(creature + "_run_anim_f")
	if run.is_empty():
		run = idle
	var sf := SpriteFrames.new()
	sf.remove_animation("default")
	for pair in [["idle", idle], ["run", run]]:
		sf.add_animation(pair[0])
		sf.set_animation_speed(pair[0], FPS)
		sf.set_animation_loop(pair[0], true)
		for t in pair[1]:
			sf.add_frame(pair[0], t)
	_frames_cache[creature] = sf
	return sf


static func animated(names: Array) -> SpriteFrames:
	for n in names:
		var f := frames(n)
		if f:
			return f
	return null


## A node for a role ("player", "child", "archivist", "shadow").
## Animated (feet at the origin) when the dungeon pack is present, a 1-bit sprite otherwise.
static func character(role: String) -> Node2D:
	var node := _character_node(role)
	if style() == "abstract":
		node.material = silhouette_material(Tiles.CHARACTER_COLORS.get(role, Color(1.0, 0.85, 0.6)))
	return node


const SILHOUETTE_SHADER := """
shader_type canvas_item;
render_mode unshaded;
uniform vec4 rim : source_color = vec4(1.0, 0.8, 0.5, 1.0);
void fragment() {
	vec4 c = texture(TEXTURE, UV);
	vec2 px = TEXTURE_PIXEL_SIZE;
	float edge = 0.0;
	edge = max(edge, 1.0 - texture(TEXTURE, UV + vec2(px.x, 0.0)).a);
	edge = max(edge, 1.0 - texture(TEXTURE, UV - vec2(px.x, 0.0)).a);
	edge = max(edge, 1.0 - texture(TEXTURE, UV + vec2(0.0, px.y)).a);
	edge = max(edge, 1.0 - texture(TEXTURE, UV - vec2(0.0, px.y)).a);
	// the figure's own shading shows through, tinted by its colour, so it reads as a figure
	float lum = dot(c.rgb, vec3(0.299, 0.587, 0.114));
	vec3 fill = mix(vec3(0.08, 0.07, 0.11), rim.rgb * 0.6, lum * 0.55);
	vec3 col = mix(fill, rim.rgb, edge * 0.95);
	COLOR = vec4(col, c.a);
}
"""


## A dark silhouette with a glowing rim in the given colour (the abstract style).
static func silhouette_material(color: Color) -> ShaderMaterial:
	var s := Shader.new()
	s.code = SILHOUETTE_SHADER
	var m := ShaderMaterial.new()
	m.shader = s
	m.set_shader_parameter("rim", color)
	return m


static func _character_node(role: String) -> Node2D:
	var sf := animated(ROLE_SPRITES.get(role, [])) if style() != "interior" else null
	if sf:
		var a := AnimatedSprite2D.new()
		a.sprite_frames = sf
		a.play("idle")
		a.frame = randi() % maxi(1, sf.get_frame_count("idle"))
		var h := sf.get_frame_texture("idle", 0).get_height()
		a.offset = Vector2(0, -h / 2.0)
		a.modulate = ROLE_TINTS.get(role, Color.WHITE)
		return a
	var cell: Vector2i = Tiles.PLAYER if role == "player" else Tiles.CHARACTER_SPRITES.get(role, Tiles.PLAYER)
	var color: Color = Color(0.95, 0.95, 1.0) if role == "player" else Tiles.CHARACTER_COLORS.get(role, Color.WHITE)
	var s := Tiles.sprite(cell, color)
	s.offset = Vector2(0, -8)
	return s


## A looping animated prop (torch, fountain...) or null.
static func prop_anim(prefix: String, fps: float = 8.0) -> AnimatedSprite2D:
	var seq := _sequence(prefix)
	if seq.is_empty():
		return null
	var sf := SpriteFrames.new()
	sf.set_animation_speed("default", fps)
	for t in seq:
		sf.add_frame("default", t)
	var a := AnimatedSprite2D.new()
	a.sprite_frames = sf
	a.play("default")
	a.frame = randi() % seq.size()
	return a


static func sprite(name: String) -> Sprite2D:
	var t := tex(name)
	if t == null:
		return null
	var s := Sprite2D.new()
	s.texture = t
	return s


## Random floor variant, mostly plain.
static func floor_name(rng: RandomNumberGenerator) -> String:
	var roll := rng.randf()
	if roll < 0.86:
		return "floor_1"
	return "floor_%d" % rng.randi_range(2, 8)


## The player's own face as pixel art (made by the brain from their Google photo), or null.
static func player_portrait() -> Texture2D:
	if not _portrait_loaded:
		_portrait_loaded = true
		var root := ProjectSettings.globalize_path("res://").trim_suffix("/").get_base_dir()
		var home := OS.get_environment("MAZE_HOME")
		if home == "" and OS.get_environment("MAZE_DEMO") != "":
			home = root.path_join("demo/home")  # demo mode: the fictional persona has no face
		var path := (home if home != "" else root).path_join("portrait.png")
		if FileAccess.file_exists(path):
			var img := Image.load_from_file(path)
			if img:
				_portrait = ImageTexture.create_from_image(img)
	return _portrait
