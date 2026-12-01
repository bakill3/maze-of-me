class_name World
extends Node2D
## The maze you walk through. Builds one room at a time from the story the brain wrote.
##
## The loop: find each act's memory, earn the character's trust (they know the lock's answer),
## bring the memory to the locked door and answer it. Your lantern burns down as you go; candles
## refill it. Let it run low and the Shadow comes for you.

signal finished(ending: Dictionary)
signal quit_requested
signal memory_picked(id: String)

const SCENE_SCRIPTS := {
	"search_bar": preload("res://scripts/scenes/search_bar.gd"),
	"desktop": preload("res://scripts/scenes/desktop.gd"),
	"names": preload("res://scripts/scenes/names.gd"),
	"playlist": preload("res://scripts/scenes/playlist.gd"),
	"arcade": preload("res://scripts/scenes/arcade.gd"),
	"clock": preload("res://scripts/scenes/clock.gd"),
	"chase": preload("res://scripts/scenes/chase.gd"),
	"mirror": preload("res://scripts/scenes/mirror.gd"),
}
## Scenes started by walking up to something in the room (the chase and the mirror start themselves).
const TRIGGERED_SCENES := ["search_bar", "desktop", "names", "playlist", "arcade", "clock"]
const SCENE_PROMPTS := {
	"search_bar": "[E] Sit at the old computer", "desktop": "[E] Wake the screen", "names": "[E] Read the door",
	"playlist": "[E] Put the record on", "arcade": "[E] Play", "clock": "[E] Look at the clock",
}

const W := 20  # room width in tiles
const H := 10  # room height in tiles (plus the wall caps drawn above the top row)
const T := 16
const ACT_NAMES := ["ACT I  ·  AWAKENING", "ACT II  ·  WHISPERS", "ACT III  ·  COLLAPSE"]
const ACT_SUBTITLES := ["", "The maze knows more than it should.", "The walls are thin now."]
const INTERACT_RANGE := 26.0
const CANDLE_RANGE := 30.0

# The lantern
const DRAIN_PER_SEC := 0.32  # full to empty in about five minutes in Act I
const CANDLE_REFILL_PER_SEC := 6.0
const SHADOW_BELOW := 30.0
const SHADOW_LEAVES_ABOVE := 45.0

const FOG_SHADER := """
shader_type canvas_item;
uniform vec4 tint : source_color = vec4(0.7, 0.7, 0.9, 0.16);
uniform float speed = 0.03;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
void fragment() {
	vec2 uv = UV * vec2(7.0, 4.0) + vec2(TIME * speed * 3.0, TIME * speed);
	float n = noise(uv) * 0.6 + noise(uv * 2.3 - vec2(TIME * speed * 2.0, 0.0)) * 0.4;
	COLOR = vec4(tint.rgb, tint.a * smoothstep(0.35, 0.95, n));
}
"""

const LANTERN_ONLY_MASK := 2  # light mask for things only the lantern reveals
const WARM_ROOMS := 3
const COLD_ROOMS := -3
const COMPANION_TRUST := 2

const VIGNETTE_SHADER := """
shader_type canvas_item;
uniform float strength = 0.8;
uniform float fear = 0.0;
uniform float dread = 0.0;
void fragment() {
	vec2 d = (UV - 0.5) * vec2(1.0, 0.8);
	float r = mix(0.32, 0.18, fear);
	float v = smoothstep(r, 0.78, length(d) * 1.35);
	float pulse = fear * 0.12 * (0.5 + 0.5 * sin(TIME * 6.0));
	COLOR = vec4(0.05 * fear, 0.0, 0.02 * fear + 0.06 * dread, clamp(v * (strength + dread * 0.15) + pulse * v, 0.0, 1.0));
}
"""

## Medium and High quality: the whole picture goes through one pass. Mood colour grading, film
## grain, chromatic aberration when the Shadow is close, and the vignette.
const POST_SHADER := """
shader_type canvas_item;
uniform sampler2D screen_tex : hint_screen_texture, filter_linear;
uniform float strength = 0.8;
uniform float fear = 0.0;
uniform vec3 tint = vec3(1.0);
uniform float saturation = 1.0;
uniform float contrast = 1.0;
uniform float grain = 0.03;
uniform float aberration = 0.0;
uniform float dread = 0.0;  // the Shadow is near: everything goes cold
float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void fragment() {
	vec2 uv = SCREEN_UV;
	vec2 off = (uv - 0.5) * aberration * 0.012;
	vec3 col = vec3(texture(screen_tex, uv + off).r, texture(screen_tex, uv).g, texture(screen_tex, uv - off).b);
	float lum = dot(col, vec3(0.299, 0.587, 0.114));
	col = mix(vec3(lum), col, saturation * (1.0 - fear * 0.35));
	col = (col - 0.5) * contrast + 0.5;
	col *= mix(tint, vec3(0.78, 0.88, 1.15), dread * 0.6);
	col += (hash(floor(FRAGCOORD.xy) + vec2(fract(TIME * 7.0) * 61.0, fract(TIME * 3.0) * 37.0)) - 0.5) * grain;
	vec2 d = (UV - 0.5) * vec2(1.0, 0.8);
	float r = mix(0.32, 0.18, fear);
	float v = smoothstep(r, 0.78, length(d) * 1.35);
	float pulse = fear * 0.12 * (0.5 + 0.5 * sin(TIME * 6.0));
	float a = clamp(v * strength + pulse * v, 0.0, 1.0);
	col = mix(col, vec3(0.05 * fear, 0.0, 0.02 * fear), a);
	COLOR = vec4(max(col, vec3(0.0)), 1.0);
}
"""

## Room changes dissolve in blocks, as if the maze rearranges itself between rooms.
const DISSOLVE_SHADER := """
shader_type canvas_item;
float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void fragment() {
	float n = hash(floor(FRAGCOORD.xy / 40.0)) * 0.8 + 0.1;
	COLOR = vec4(COLOR.rgb, smoothstep(n - 0.1, n + 0.1, COLOR.a));
}
"""

## Colour grading per mood: tint, saturation, contrast.
const GRADES := {
	"happy": [Vector3(1.06, 1.0, 0.9), 1.1, 1.0],
	"sad": [Vector3(0.88, 0.95, 1.1), 0.65, 0.95],
	"angry": [Vector3(1.12, 0.92, 0.86), 1.05, 1.12],
	"neutral": [Vector3(1.0, 1.0, 1.0), 0.85, 1.0],
	"heart": [Vector3(1.06, 0.95, 1.0), 1.0, 1.02],
}

var run: Dictionary = {}
var rooms: Dictionary = {}
var room_id := ""
var player: Player
var ui: GameUI
var sfx: Sfx
var light := 100.0

var _room_root: Node2D
var _camera: Camera2D
var _fade_rect: ColorRect
var _vignette: ShaderMaterial
var _interactables: Array = []  # [{type, id, node, label, ...}]
var _focus: Dictionary = {}
var _lock_blockers: Dictionary = {}  # direction -> StaticBody2D
var _door_markers: Array = []  # [{node, center, seen, dir}]
var _transitioning := false
var _talking_to := ""
var _candles: Array = []  # [{light, phase, pos}]
var _stalker: ShadowStalker
var _stalker_timer := 0.0
var _time := 0.0
var _post := false  # the full post-processing pass is on (Medium and High)
var _mood := "neutral"
var _reactive: Array = []  # [node, anchor]: objects that brighten as you pass
var _zoom_target := 2.0
var _flash_rect: ColorRect
var _cold_flames: Array = []  # [{node, pos, lit}] in this room
var _companions: Dictionary = {}  # character id -> the wisp following you
var _cold_room := false
var _dread := 0.0
var _shadow_mode := 0
var _scene: MazeScene
var scene_active := false  # a scene covers the screen: the lantern and the Shadow wait
var _chase_pending := false
var _blackout := false
var _ambient: CanvasModulate
var _ambient_base := Color.WHITE
var _last_scare := -999.0
var _music_timer := 0.5
var _whisper_timer := 20.0
var _flashed_rooms: Dictionary = {}
var _polling_music := false
var _cam_target := Vector2.ZERO
var _step_timer := 0.0
var _paused := false
var _shake := 0.0
var _guide_timer := 0.0
var _entered_at_ms := 0
const DOOR_GRACE_MS := 400


func _ready() -> void:
	_room_root = Node2D.new()
	add_child(_room_root)

	player = Player.new()
	player.z_index = 5
	add_child(player)

	_camera = Camera2D.new()
	_camera.position = Vector2(W * T / 2.0, (H * T - T) / 2.0)
	_camera.zoom = Vector2(2, 2)
	_cam_target = _camera.position
	add_child(_camera)

	var fx := CanvasLayer.new()
	fx.layer = 5
	add_child(fx)
	var vignette := ColorRect.new()
	vignette.set_anchors_preset(Control.PRESET_FULL_RECT)
	vignette.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_post = Prefs.quality() >= 1
	_vignette = _shader_material(POST_SHADER if _post else VIGNETTE_SHADER)
	if _post:
		_vignette.set_shader_parameter("grain", 0.03 if Prefs.quality() == 1 else 0.045)
	vignette.material = _vignette
	fx.add_child(vignette)
	_fade_rect = ColorRect.new()
	_fade_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_fade_rect.color = Color.BLACK
	_fade_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fade_rect.material = _shader_material(DISSOLVE_SHADER)
	fx.add_child(_fade_rect)
	_flash_rect = ColorRect.new()  # flashes stay smooth (the fade dissolves in blocks)
	_flash_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_flash_rect.color = Color(1, 1, 1, 0)
	_flash_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	fx.add_child(_flash_rect)

	sfx = Sfx.new()
	add_child(sfx)

	ui = GameUI.new()
	add_child(ui)
	ui.said.connect(_on_said)
	ui.dialogue_closed.connect(_on_dialogue_closed)
	ui.puzzle_chosen.connect(_on_puzzle_chosen)
	ui.puzzle_ordered.connect(_on_puzzle_ordered)
	ui.puzzle_closed.connect(_unfreeze)
	ui.memory_closed.connect(_unfreeze)
	ui.choice_made.connect(_on_choice)
	_warm_shaders()


## Draw every custom shader once, invisibly, when the world starts. Otherwise the first Shadow
## (or the first character, or the first fog) stutters for ~100 ms while its shader compiles.
func _warm_shaders() -> void:
	var layer := CanvasLayer.new()
	layer.layer = -10
	add_child(layer)
	var materials: Array = [
		_shader_material(ShadowStalker.SMOKE_SHADER), Art.silhouette_material(Color.WHITE),
		_shader_material(FOG_SHADER), _shader_material(AbstractPainter.FLOOR_SHADER),
		_shader_material(POST_SHADER), _shader_material(VIGNETTE_SHADER), _shader_material(DISSOLVE_SHADER),
	]
	var light_only := CanvasItemMaterial.new()
	light_only.light_mode = CanvasItemMaterial.LIGHT_MODE_LIGHT_ONLY
	var unshaded := CanvasItemMaterial.new()
	unshaded.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	materials += [light_only, unshaded]
	for m in materials:
		var r := TextureRect.new()
		r.texture = Tiles.dot()
		r.size = Vector2(2, 2)
		r.modulate = Color(1, 1, 1, 0.01)
		r.material = m
		layer.add_child(r)
	await get_tree().process_frame
	await get_tree().process_frame
	layer.queue_free()


func _unfreeze() -> void:
	player.frozen = false
	if _chase_pending:  # the last lock just opened: now it comes
		_chase_pending = false
		_start_scene(room_id)


func _shader_material(code: String) -> ShaderMaterial:
	var s := Shader.new()
	s.code = code
	var m := ShaderMaterial.new()
	m.shader = s
	return m


## Start (or resume) a journey with the data from /run/new.
func begin(data: Dictionary) -> void:
	run = data
	for r in run["rooms"]:
		rooms[r["id"]] = r
	var state: Dictionary = run["state"]
	light = float(state.get("light", 100.0))
	ui.minimap.setup(rooms)
	ui.set_objective(state.get("objective", ""))
	_refresh_inventory()
	_refresh_companions(false)
	_enter_room(state["current"], "")


# ---------------------------------------------------------------------- rooms
var _entering := false
var _queued_room: Array = []  # [id, from_dir] requested while another room was being entered


func _enter_room(id: String, from_dir: String) -> void:
	if _entering:
		_queued_room = [id, from_dir]
		return
	_entering = true
	await _do_enter_room(id, from_dir)
	_entering = false
	if not _queued_room.is_empty():
		var next: Array = _queued_room
		_queued_room = []
		await _enter_room(next[0], next[1])


func _do_enter_room(id: String, from_dir: String) -> void:
	room_id = id
	var room: Dictionary = rooms[id]
	var visited: Array = run["state"]["visited"]
	var first_time := not visited.has(id)
	if first_time:
		visited.append(id)
	run["state"]["current"] = id
	var act := int(room["act"])

	# A new act begins: a moment of black, its name, then the room.
	if first_time and room["role"] == "hub" and act > 1:
		_transitioning = true
		player.frozen = true
		await ui.cinematic(ACT_NAMES[act - 1], ACT_SUBTITLES[act - 1], 2.2)
		player.frozen = false
		_transitioning = false

	_build_room(room)
	player.position = _spawn_point(from_dir)
	# the deeper you go, the more the maze admits it knows you
	var who := String(run.get("player_name", "")).split(" ")[0]
	var titles := ["Maze of Me", "Maze of Me - %s is still inside" % who if who != "" else "Maze of Me",
		"Maze of Me - it knows you're here"]
	if DisplayServer.get_name() != "headless":
		get_window().title = titles[clampi(act - 1, 0, 2)]
	if act >= 2 and not first_time and room["role"] == "hub":
		_hall_scare()
	if act >= 2 and first_time and not _flashed_rooms.has(id) and room["role"] != "heart":
		_flashed_rooms[id] = true
		get_tree().create_timer(randf_range(2.5, 6.0)).timeout.connect(_subliminal)
	player.velocity = Vector2.ZERO
	_entered_at_ms = Time.get_ticks_msec()
	create_tween().tween_property(_fade_rect, "color:a", 0.0, 0.6)
	sfx.ambient("heart" if room["role"] == "heart" else String(room["mood"]))
	ui.minimap.refresh(visited, id)
	_despawn_stalker()
	_stalker_timer = 4.0
	if first_time or from_dir == "":
		ui.show_title_card(ACT_NAMES[act - 1], room["title"])
		ui.show_caption(room["description"])
		_narrate(room["description"])
	_post_enter(id)


func _post_enter(id: String) -> void:
	var res := await Brain.post("/enter", {"room": id, "light": light})
	if res.has("objective"):
		ui.set_objective(res["objective"])
	if res.get("gentle", false):
		_set_gentle()
	var remark := String(res.get("remark", ""))
	if remark != "":
		# the narrator noticed how you're walking the maze: said after the room's own caption
		var wait := Timer.new()  # a child timer: if the world is gone, this simply never fires
		wait.one_shot = true
		add_child(wait)
		wait.start(4.5)
		await wait.timeout
		wait.queue_free()
		if room_id == id and not ui.is_busy():
			ui.show_caption(remark)
			_narrate(remark)


func _narrate(text: String) -> void:
	if not Prefs.get_value("voices", true):
		return
	var res := await Brain.post("/voice", {"text": text, "speaker": "narrator"}, 20.0)
	if res.get("path") and not ui.is_busy():
		sfx.voice(res["path"])


## Ask the brain to speak a line and play it. Returns the clip length (0 = no voice).
func _speak(text: String, speaker: String) -> float:
	if not Prefs.get_value("voices", true):
		return 0.0
	var res := await Brain.post("/voice", {"text": text, "speaker": speaker}, 20.0)
	if res.get("path"):
		return sfx.voice(res["path"])
	return 0.0


func _go(direction: String) -> void:
	if _transitioning:
		return
	var exit: Dictionary = rooms[room_id]["exits"][direction]
	if exit["locked"]:
		return
	_transitioning = true
	player.frozen = true
	sfx.play("door", -10.0, 0.1)
	sfx.stop_voice()
	var tw := create_tween()
	tw.tween_property(_fade_rect, "color:a", 1.0, 0.35)
	await tw.finished
	await _enter_room(exit["to"], {"N": "S", "S": "N", "E": "W", "W": "E"}[direction])
	player.frozen = false
	_transitioning = false


func _spawn_point(from_dir: String) -> Vector2:
	match from_dir:
		"N": return Vector2(W * T / 2.0, T * 2.0)
		"S": return Vector2(W * T / 2.0, (H - 2) * T)
		"W": return Vector2(T * 2.0, H * T / 2.0)
		"E": return Vector2((W - 2) * T, H * T / 2.0)
	return Vector2(W * T / 2.0, (H - 3) * T)


func _door_tiles(direction: String) -> Array:
	match direction:
		"N": return [Vector2i(9, 0), Vector2i(10, 0)]
		"S": return [Vector2i(9, H - 1), Vector2i(10, H - 1)]
		"W": return [Vector2i(0, 4), Vector2i(0, 5)]
		"E": return [Vector2i(W - 1, 4), Vector2i(W - 1, 5)]
	return []


func _cell_pos(cell: Vector2i) -> Vector2:
	return Vector2(cell.x * T + T / 2.0, cell.y * T + T / 2.0)


func _build_room(room: Dictionary) -> void:
	for c in _room_root.get_children():
		c.queue_free()
	_interactables.clear()
	_lock_blockers.clear()
	_door_markers.clear()
	_candles.clear()
	_reactive.clear()
	_cold_flames.clear()
	_unfocus_camera()
	_focus = {}
	ui.set_prompt("")

	var mood: String = "heart" if room["role"] == "heart" else String(room["mood"])
	var pal: Array = Tiles.palette(mood)
	_mood = mood
	sfx.set_song_clear(room["role"] == "heart")  # at the heart, the songs come through clearly
	sfx.set_voice_room({"hub": 0.55, "heart": 0.9}.get(String(room["role"]), 0.38))
	if _post:
		var grade: Array = GRADES.get(mood, GRADES["neutral"])
		_vignette.set_shader_parameter("tint", grade[0])
		_vignette.set_shader_parameter("saturation", grade[1])
		_vignette.set_shader_parameter("contrast", grade[2])
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(String(run["title"]) + String(room["id"]))
	var style := Art.style()
	var dungeon := style == "dungeon"
	var tint := Color.WHITE.lerp(pal[0], 0.35)

	var ambient := CanvasModulate.new()
	ambient.color = (pal[2] as Color).darkened(0.5 if dungeon else 0.35)
	if style == "abstract":  # the light style needs the room itself to read, not just its outlines
		ambient.color = (pal[2] as Color).lerp(Color(0.62, 0.6, 0.68), 0.35)
	# How you've treated them shows in the rooms: warmer and lighter, or colder and darker.
	var warmth := _warmth()
	_cold_room = warmth <= COLD_ROOMS and room["role"] != "heart"
	if warmth >= WARM_ROOMS:
		ambient.color = ambient.color.lightened(0.12).lerp(Color(1.0, 0.85, 0.7), 0.06)
	elif _cold_room:
		ambient.color = ambient.color.darkened(0.3).lerp(Color(0.5, 0.6, 0.9), 0.1)
	_room_root.add_child(ambient)
	_ambient = ambient
	_ambient_base = ambient.color
	_blackout = false

	var floor_rect := ColorRect.new()
	floor_rect.size = Vector2(W * T, H * T)
	floor_rect.color = (pal[1] as Color).darkened(0.55)
	floor_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	floor_rect.z_index = -3
	_room_root.add_child(floor_rect)

	var openings := {}
	for d in room["exits"]:
		for cell in _door_tiles(d):
			openings[cell] = d

	var walls := StaticBody2D.new()
	_room_root.add_child(walls)
	if style == "interior" or style == "abstract":
		var painter = InteriorPainter if style == "interior" else AbstractPainter
		painter.paint(self, room, mood, pal, rng, openings, walls)
		for d in room["exits"]:
			_add_exit(room, d)
		_add_contents(room)
		_add_atmosphere(pal)
		return
	var floor_tint := Color(0.8, 0.77, 0.8) * Color.WHITE.lerp(pal[0], 0.25)
	var wall_tint := Color.WHITE.lerp(pal[0], 0.3)
	for y in H:
		for x in W:
			var cell := Vector2i(x, y)
			var pos := _cell_pos(cell)
			var edge := x == 0 or y == 0 or x == W - 1 or y == H - 1
			var solid := edge and not openings.has(cell)
			if dungeon:
				if y > 0:
					_add_floor_sprite(pos, true, floor_tint, pal, rng)
				if solid:
					_add_dungeon_wall(cell, pos, wall_tint, rng)
					_add_wall_collision(walls, cell, pos, true)
			elif solid:
				var w := Tiles.sprite(Tiles.WALL, (pal[0] as Color).darkened(rng.randf_range(0.0, 0.25)))
				w.position = pos
				_room_root.add_child(w)
				_add_wall_collision(walls, cell, pos, false)
			else:
				_add_floor_sprite(pos, false, tint, pal, rng)

	for d in room["exits"]:
		_add_exit(room, d)
	_add_props(mood, pal, rng, dungeon, wall_tint)
	_add_contents(room)
	_add_atmosphere(pal)


## Something that casts a shadow from the lantern and candles (a rectangle on the floor).
func add_occluder(center: Vector2, size: Vector2) -> void:
	if Prefs.quality() < 1:
		return
	var occ := LightOccluder2D.new()
	var poly := OccluderPolygon2D.new()
	var h := size / 2.0
	poly.polygon = PackedVector2Array([Vector2(-h.x, -h.y), Vector2(h.x, -h.y), Vector2(h.x, h.y), Vector2(-h.x, h.y)])
	occ.occluder = poly
	occ.position = center
	_room_root.add_child(occ)


## A solid rectangle the player (and the Shadow) can't walk through.
func add_solid(center: Vector2, size: Vector2) -> void:
	var body := StaticBody2D.new()
	var shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = size
	shape.shape = rect
	body.position = center
	body.add_child(shape)
	_room_root.add_child(body)


## An object that brightens as you walk past it (used by the room painters).
func add_reactive(node: CanvasItem, anchor: Vector2) -> void:
	_reactive.append([node, anchor])


## Add a node to the room (used by the room painters).
func add_to_room(node: Node) -> void:
	_room_root.add_child(node)


func _add_wall_collision(walls: StaticBody2D, cell: Vector2i, pos: Vector2, thin: bool) -> void:
	var shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(T, T)
	var at := pos
	# The dungeon art draws side and bottom walls as thin bars at the outer edge: match them.
	if thin and cell.y > 0:
		if cell.y == H - 1:
			rect.size = Vector2(T, 6)
			at += Vector2(0, 5)
		elif cell.x == 0:
			rect.size = Vector2(6, T)
			at += Vector2(-5, 0)
		elif cell.x == W - 1:
			rect.size = Vector2(6, T)
			at += Vector2(5, 0)
	shape.shape = rect
	shape.position = at
	walls.add_child(shape)


func _add_floor_sprite(pos: Vector2, dungeon: bool, tint: Color, pal: Array, rng: RandomNumberGenerator) -> void:
	if dungeon:
		var s := Art.sprite(Art.floor_name(rng))
		if s:
			s.position = pos
			s.modulate = tint
			s.z_index = -2
			_room_root.add_child(s)
		return
	if rng.randf() < 0.12:
		var f: Vector2i = Tiles.FLOORS[rng.randi() % 2]
		var fs := Tiles.sprite(f, (pal[1] as Color) * Color(1, 1, 1, 0.22))
		fs.position = pos
		fs.z_index = -1
		_room_root.add_child(fs)


## Brick faces with caps along the top, thin bars down the sides, a ledge along the bottom.
func _add_dungeon_wall(cell: Vector2i, pos: Vector2, tint: Color, rng: RandomNumberGenerator) -> void:
	var piece := ""
	var cap := ""
	if cell.y == 0:
		if cell.x == 0:
			piece = "wall_edge_left"
			cap = "wall_edge_top_left"
		elif cell.x == W - 1:
			piece = "wall_edge_right"
			cap = "wall_edge_top_right"
		else:
			piece = "wall_mid"
			cap = "wall_top_mid"
			var roll := rng.randf()
			if roll < 0.05:
				piece = "wall_hole_1"
			elif roll < 0.09:
				piece = "wall_hole_2"
			elif roll < 0.12:
				piece = "wall_goo"
	elif cell.y == H - 1:
		if cell.x == 0:
			piece = "wall_edge_bottom_left"
		elif cell.x == W - 1:
			piece = "wall_edge_bottom_right"
		else:
			piece = "wall_top_mid"
	elif cell.x == 0:
		piece = "wall_edge_mid_left"
	else:
		piece = "wall_edge_mid_right"
	var shade := tint.darkened(rng.randf_range(0.0, 0.12))
	var s := Art.sprite(piece)
	if s:
		s.position = pos
		s.modulate = shade
		_room_root.add_child(s)
	if cap != "":
		var c := Art.sprite(cap)
		if c:
			c.position = pos + Vector2(0, -T)
			c.modulate = shade
			_room_root.add_child(c)


func _add_exit(room: Dictionary, d: String) -> void:
	var exit: Dictionary = room["exits"][d]
	var tiles: Array = _door_tiles(d)
	var center := Vector2.ZERO
	for cell in tiles:
		center += _cell_pos(cell)
	center /= tiles.size()

	var area := Area2D.new()
	var shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(tiles.size() * T, 6) if d in ["N", "S"] else Vector2(6, tiles.size() * T)
	shape.shape = rect
	var outward := {"N": Vector2(0, -6), "S": Vector2(0, 6), "W": Vector2(-6, 0), "E": Vector2(6, 0)}
	area.position = center + outward[d]
	area.add_child(shape)
	area.body_entered.connect(_on_door_entered.bind(d))
	_room_root.add_child(area)

	if exit["locked"]:
		var blocker := StaticBody2D.new()
		var bshape := CollisionShape2D.new()
		var brect := RectangleShape2D.new()
		brect.size = Vector2(tiles.size() * T, T) if d in ["N", "S"] else Vector2(T, tiles.size() * T)
		bshape.shape = brect
		blocker.position = center
		blocker.add_child(bshape)
		var leaf := Art.sprite("doors_leaf_closed") if Art.style() == "dungeon" else null
		if leaf:
			leaf.position = Vector2(0, -8)
			blocker.add_child(leaf)
		elif Art.style() == "abstract":
			var bar_size := Vector2(tiles.size() * T, T) if d in ["N", "S"] else Vector2(T, tiles.size() * T)
			blocker.add_child(GlowObjects.gate(Color(1.0, 0.8, 0.45), bar_size))
		else:
			for cell in tiles:
				var s := Tiles.sprite(Tiles.DOOR_LOCK, Color(1.0, 0.85, 0.5))
				s.position = _cell_pos(cell) - center
				blocker.add_child(s)
		var glow := Tiles.light(Color(1.0, 0.8, 0.45), 0.45, 0.7)
		blocker.add_child(glow)
		_room_root.add_child(blocker)
		_lock_blockers[d] = blocker
		_interactables.append({"type": "lock", "id": exit["lock"], "node": blocker, "dir": d,
			"label": "[E] Touch the lock", "glow": glow})

	# A small marker that says where this way leads.
	var marker := Label.new()
	var ls := LabelSettings.new()
	ls.font_size = 12
	ls.outline_size = 4
	ls.outline_color = Color(0, 0, 0, 0.9)
	marker.label_settings = ls
	marker.scale = Vector2(0.5, 0.5)
	marker.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	marker.size = Vector2(160, 20)
	var inward := {"N": Vector2(0, 14), "S": Vector2(0, -20), "W": Vector2(30, -4), "E": Vector2(-30, -4)}
	marker.position = center + inward[d] - Vector2(40, 5)
	marker.z_index = 9
	var dest: Dictionary = rooms[exit["to"]]
	var seen: bool = (run["state"]["visited"] as Array).has(exit["to"])
	var arrows := {"N": "▲", "S": "▼", "W": "◀", "E": "▶"}
	marker.text = arrows[d]
	_room_root.add_child(marker)
	_door_markers.append({"node": marker, "center": center, "seen": seen, "dir": d,
		"arrow": arrows[d], "name": String(dest["title"]) if seen else "?"})


func _on_door_entered(body: Node, d: String) -> void:
	# Doors on opposite walls sit at mirror-image spots. Right after a room is built, the physics
	# engine still has the player at their old position for a frame, so the new room's door "sees"
	# them and fires. Ignore doors briefly after arriving, or the player bounces straight through.
	if body != player or Time.get_ticks_msec() - _entered_at_ms < DOOR_GRACE_MS:
		return
	_go(d)


func _add_props(mood: String, pal: Array, rng: RandomNumberGenerator, dungeon: bool, tint: Color) -> void:
	var spots: Array = []
	for x in range(2, W - 2):
		if x < 8 or x > 11:
			spots.append(Vector2i(x, 1))
			spots.append(Vector2i(x, H - 2))
	for y in range(2, H - 2):
		if y < 4 or y > 5:
			spots.append(Vector2i(1, y))
			spots.append(Vector2i(W - 2, y))
	for i in range(spots.size() - 1, 0, -1):  # shuffle with the room RNG: same room, same look
		var j := rng.randi_range(0, i)
		var tmp = spots[i]
		spots[i] = spots[j]
		spots[j] = tmp
	var props: Array = Tiles.PROPS[mood if Tiles.PROPS.has(mood) else "neutral"]
	var dungeon_props := ["crate", "skull", "chest_empty_open_anim_f0", "flask_big_green", "crate", "skull"]
	var count := rng.randi_range(5, 8)
	for i in mini(count, spots.size()):
		var cell: Vector2i = spots[i]
		var pos := _cell_pos(cell)
		if i < 3 or rng.randf() < 0.2:
			_add_candle(pos, rng)
		elif dungeon and rng.randf() < 0.7:
			var ds := Art.sprite(dungeon_props[rng.randi() % dungeon_props.size()])
			if ds:
				ds.position = pos
				ds.modulate = tint
				_room_root.add_child(ds)
				add_occluder(pos + Vector2(0, 3), Vector2(12, 8))
		else:
			var p: Vector2i = props[rng.randi() % props.size()]
			var s := Tiles.sprite(p, (pal[0] as Color).lightened(0.1))
			s.position = pos
			_room_root.add_child(s)
	# Banners and a fountain on the top wall, when the dungeon art is available.
	if dungeon:
		var fountain_x := -1
		if rng.randf() < 0.45:
			fountain_x = [4, 15][rng.randi() % 2]
			var blue := mood in ["sad", "neutral", "heart"]
			_add_fountain(fountain_x, rng, "blue" if blue else "red",
				Color(0.5, 0.7, 1.0) if blue else Color(1.0, 0.45, 0.35))
		var names := ["wall_banner_red", "wall_banner_blue", "wall_banner_green", "wall_banner_yellow"]
		for x in [3, 6, 13, 16]:
			if x != fountain_x and rng.randf() < 0.45:
				var b := Art.sprite(names[rng.randi() % names.size()])
				if b:
					b.position = _cell_pos(Vector2i(x, 0))
					b.modulate = tint
					_room_root.add_child(b)


func _add_candle(pos: Vector2, rng: RandomNumberGenerator) -> void:
	var flame := _wisp(Color(1.0, 0.7, 0.35))  # a floating flame: safe light in any art style
	flame.position = pos
	_room_root.add_child(flame)
	sfx.loop_at(flame, "crackle", -22.0, 110.0)
	_float(flame, 1.0)  # after positioning: the float tween starts from the current height
	_add_candle_light(pos, rng)


## A warm light that refills the lantern (candles, wisps, lamps).
func _add_candle_light(pos: Vector2, rng: RandomNumberGenerator) -> void:
	var l := Tiles.light(Color(1.0, 0.7, 0.4), 0.65, 0.85)
	l.position = pos + Vector2(0, -4)
	l.shadow_enabled = Prefs.quality() >= 2
	l.shadow_filter = Light2D.SHADOW_FILTER_PCF5
	_room_root.add_child(l)
	_candles.append({"light": l, "phase": rng.randf() * TAU, "pos": pos})


## Make a light flicker with the room's candles; `screen` flickers like a TV instead of a flame.
func flicker_light(l: PointLight2D, phase: float, screen: bool = false) -> void:
	_candles.append({"light": l, "phase": phase, "pos": l.position, "screen": screen})


func _wisp(color: Color) -> Node2D:
	var holder := Node2D.new()
	var core := CPUParticles2D.new()
	core.texture = Tiles.dot()
	core.amount = 18
	core.lifetime = 0.7
	core.emission_shape = CPUParticles2D.EMISSION_SHAPE_SPHERE
	core.emission_sphere_radius = 1.5
	core.direction = Vector2(0, -1)
	core.spread = 25.0
	core.gravity = Vector2(0, -28)
	core.initial_velocity_min = 4.0
	core.initial_velocity_max = 10.0
	core.scale_amount_min = 0.8
	core.scale_amount_max = 1.6
	var ramp := Gradient.new()
	ramp.set_color(0, Color(1.0, 0.95, 0.8, 1.0))
	ramp.set_color(1, Color(color.r, color.g * 0.5, color.b * 0.3, 0.0))
	ramp.add_point(0.35, Color(color.r, color.g, color.b, 0.9))
	core.color_ramp = ramp
	var mat := CanvasItemMaterial.new()
	mat.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	core.material = mat
	core.position = Vector2(0, -2)
	holder.add_child(core)
	return holder


func _add_fountain(x: int, rng: RandomNumberGenerator, color_name: String, light_color: Color) -> void:
	var top := Art.sprite("wall_fountain_top_1")
	var mid := Art.prop_anim("wall_fountain_mid_%s_anim_f" % color_name, 6.0)
	var basin := Art.prop_anim("wall_fountain_basin_%s_anim_f" % color_name, 6.0)
	if top == null or mid == null or basin == null:
		return
	top.position = _cell_pos(Vector2i(x, -1))
	mid.position = _cell_pos(Vector2i(x, 0))
	basin.position = _cell_pos(Vector2i(x, 1))
	for n in [top, mid, basin]:
		_room_root.add_child(n)
	var l := Tiles.light(light_color, 0.7, 0.8)
	l.position = basin.position
	_room_root.add_child(l)
	_candles.append({"light": l, "phase": rng.randf() * TAU, "pos": basin.position})


func _add_contents(room: Dictionary) -> void:
	var center := Vector2(W * T / 2.0, H * T / 2.0)
	if room.get("character"):
		_add_character(room["character"], center + Vector2(0, -16))
	if room["role"] == "heart":
		var ids: Array = room["characters"]
		var spots := [center + Vector2(-64, -8), center + Vector2(0, -20), center + Vector2(64, -8)]
		for i in ids.size():
			_add_character(ids[i], spots[i])
		var altar: Node2D = GlowObjects.heart(Color(1.0, 0.55, 0.65)) if Art.style() == "abstract" \
			else Tiles.sprite(Tiles.ALTAR, Color(1.0, 0.5, 0.6))
		altar.position = center + Vector2(0, 14)
		if Art.style() != "abstract":
			altar.scale = Vector2(1.5, 1.5)
		altar.add_child(Tiles.light(Color(1.0, 0.55, 0.65), 0.8, 0.7))
		_room_root.add_child(altar)
		_float(altar, 2.0)
		_interactables.append({"type": "altar", "id": "heart", "node": altar,
			"label": "[E] Answer the heart of the maze"})
		# A mirror above the altar shows your own face.
		var face := Art.player_portrait()
		if face:
			var mirror := Sprite2D.new()
			mirror.texture = face
			mirror.scale = Vector2(0.14, 0.14)
			mirror.position = Vector2(W * T / 2.0, T * 0.35)
			mirror.z_index = 2
			mirror.modulate = Color(0.9, 0.85, 1.0)
			mirror.add_child(Tiles.light(Color(0.85, 0.8, 1.0), 3.5, 0.5))
			_room_root.add_child(mirror)
	_add_writings(room.get("writings", []))
	if String(room.get("lantern_text", "")) != "":
		_add_lantern_writing(String(room["lantern_text"]), center + Vector2(0, 24))
	if room.get("secret"):
		_add_cold_flames(String(room["secret"]), center)
	if _warmth() >= WARM_ROOMS and room["role"] != "heart":
		_add_candle(center + Vector2(0, 56), RandomNumberGenerator.new())  # a kindness, returned
	var sc = room.get("scene")
	var pending: bool = sc is Dictionary and TRIGGERED_SCENES.has(String(sc.get("kind", "")))
	if pending:
		_add_scene_trigger(room, sc)
	var mem = room.get("memory")
	if mem and not (run["state"]["inventory"] as Array).has(mem) and not pending:
		spawn_memory(String(mem), center)


## Put a room's memory in the world (where the room keeps it, or where a scene drops it).
func spawn_memory(mem: String, pos: Vector2) -> void:
	if mem == "" or (run["state"]["inventory"] as Array).has(mem):
		return
	var index := int(String(mem).substr(1)) - 1
	var flasks := ["flask_big_yellow", "flask_big_blue", "flask_big_red"]
	var item: Node2D = Art.sprite(flasks[index % 3]) if Art.style() == "dungeon" else null
	if item == null and Art.style() == "abstract":
		item = GlowObjects.memory_shard(Color(1.0, 0.88, 0.6))
	if item == null:
		item = Tiles.sprite(Tiles.MEMORY_SPRITES[index % 3], Color(1.0, 0.9, 0.65))
	item.position = pos
	item.add_child(Tiles.light(Color(1.0, 0.85, 0.55), 0.5, 0.75))
	item.add_child(_sparkles(Color(1.0, 0.9, 0.6), 12, 10.0))
	_room_root.add_child(item)
	_float(item, 3.0)
	_interactables.append({"type": "memory", "id": mem, "node": item,
		"label": "[E] Pick up %s" % run["memories"][mem]["name"]})


## Your real things scrawled on the walls and floor. Half are faint but always there; the other
## half only show up when your lantern is close.
func _add_writings(texts: Array) -> void:
	var spots := [Vector2(64, 22), Vector2(256, 22), Vector2(72, 140), Vector2(248, 140)]
	for i in mini(texts.size(), spots.size()):
		var l := Style.label(String(texts[i]), "hand", 8, Color(0.92, 0.85, 0.78, 0.5 if i % 2 == 0 else 0.95))
		l.label_settings.font_size = 8
		l.label_settings.outline_size = 0
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		l.size = Vector2(112, 24)
		l.position = spots[i] - Vector2(56, 8)
		l.pivot_offset = Vector2(56, 8)
		l.rotation = [-0.06, 0.05, 0.03, -0.04][i]
		l.z_index = -2
		var m := CanvasItemMaterial.new()
		if i % 2 == 0:
			m.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
		else:
			m.light_mode = CanvasItemMaterial.LIGHT_MODE_LIGHT_ONLY
			l.light_mask = LANTERN_ONLY_MASK
		l.material = m
		_room_root.add_child(l)


## Words on the floor that only the lantern's light reveals (candles don't).
func _add_lantern_writing(text: String, pos: Vector2) -> void:
	var l := Style.label(text, "hand", 9, Color(1.0, 0.92, 0.75, 0.95))
	l.label_settings.outline_size = 0
	l.size = Vector2(220, 14)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.position = pos - Vector2(110, 7)
	l.rotation = -0.03
	l.pivot_offset = Vector2(110, 7)
	var m := CanvasItemMaterial.new()
	m.light_mode = CanvasItemMaterial.LIGHT_MODE_LIGHT_ONLY
	l.material = m
	l.light_mask = LANTERN_ONLY_MASK
	l.z_index = -2
	_room_root.add_child(l)


## Three cold flames. Bring your lantern close to each to wake it; when all three burn, a
## secret side memory appears. Woken flames become candles (safe light).
func _add_cold_flames(sid: String, center: Vector2) -> void:
	var found: bool = (run["state"].get("secrets_found", []) as Array).has(sid)
	for p in [center + Vector2(-32, 54), center + Vector2(32, 54), center + Vector2(0, -50)]:
		var bowl := Node2D.new()
		bowl.position = p
		var line := Line2D.new()
		line.points = PackedVector2Array([Vector2(-5, -2), Vector2(-3, 2), Vector2(3, 2), Vector2(5, -2)])
		line.width = 1.0
		line.default_color = Color(0.7, 0.75, 0.9, 0.7)
		var unshaded := CanvasItemMaterial.new()
		unshaded.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
		line.material = unshaded
		bowl.add_child(line)
		var ember := _sparkles(Color(0.6, 0.7, 1.0), 3, 2.0)  # a faint cold ember
		ember.position = Vector2(0, -3)
		bowl.add_child(ember)
		_room_root.add_child(bowl)
		var flame := {"node": bowl, "pos": p, "lit": false, "secret": sid}
		_cold_flames.append(flame)
		if found:
			_kindle(flame, true)


func _kindle(flame: Dictionary, quiet: bool = false) -> void:
	flame["lit"] = true
	_add_candle(flame["pos"] + Vector2(0, -5), RandomNumberGenerator.new())
	if quiet:
		return
	light = maxf(0.0, light - 6.0)  # waking a flame costs a little of your own
	sfx.play("blip", -6.0, 0.15)
	_burst(flame["pos"], Color(1.0, 0.75, 0.4))
	var lit := 0
	for f in _cold_flames:
		lit += 1 if f["lit"] else 0
	if lit < _cold_flames.size():
		ui.toast("A cold flame wakes. %d of %d." % [lit, _cold_flames.size()], Color(1.0, 0.8, 0.5))
		return
	# all three: the secret shows itself
	var sid: String = flame["secret"]
	var shard := GlowObjects.memory_shard(Color(0.65, 0.8, 1.0))
	shard.position = Vector2(W * T / 2.0, H * T / 2.0 + 40)
	shard.add_child(Tiles.light(Color(0.6, 0.75, 1.0), 0.5, 0.7))
	shard.add_child(_sparkles(Color(0.7, 0.85, 1.0), 12, 10.0))
	_room_root.add_child(shard)
	_float(shard, 2.0)
	_burst(shard.position, Color(0.7, 0.85, 1.0))
	sfx.play("pickup", -4.0)
	ui.toast("Something was hidden here.", Color(0.7, 0.85, 1.0))
	_interactables.append({"type": "secret", "id": sid, "node": shard,
		"label": "[E] Take the hidden memory"})


func _check_cold_flames() -> void:
	for f in _cold_flames:
		if not f["lit"] and player.position.distance_to(f["pos"]) < 16.0:
			if light >= 15.0:
				_kindle(f)
			elif not f.get("warned", false):
				f["warned"] = true
				ui.toast("Your light is too weak to wake it.", Color(0.7, 0.75, 0.9))


## They seem to be going through something hard: the Shadow leaves and the lantern lasts longer.
func _set_gentle() -> void:
	if run["state"].get("gentle", false):
		return
	run["state"]["gentle"] = true
	_despawn_stalker()
	light = maxf(light, 60.0)


func _warmth() -> int:
	var total := 0
	for cid in run.get("characters", {}):
		total += int(run["characters"][cid].get("trust", 0))
	return total


## Warm characters send their light with you: a wisp in their colour that follows you and
## slows your lantern's drain.
func _refresh_companions(announce: bool = true) -> void:
	for cid in run.get("characters", {}):
		var warm := int(run["characters"][cid].get("trust", 0)) >= COMPANION_TRUST
		if warm and not _companions.has(cid):
			var w := _wisp(Tiles.CHARACTER_COLORS.get(cid, Color(1.0, 0.85, 0.6)))
			var l := Tiles.light(Tiles.CHARACTER_COLORS.get(cid, Color(1.0, 0.85, 0.6)), 0.35, 0.5)
			w.add_child(l)
			w.position = player.position
			w.z_index = 6
			add_child(w)
			_companions[cid] = w
			if announce:
				ui.toast("%s's light walks with you now." % run["characters"][cid]["name"],
					Tiles.CHARACTER_COLORS.get(cid, Color.WHITE))
		elif not warm and _companions.has(cid):
			(_companions[cid] as Node2D).queue_free()
			_companions.erase(cid)


func _move_companions(delta: float) -> void:
	var i := 0
	for cid in _companions:
		var w: Node2D = _companions[cid]
		var angle := _time * 1.3 + i * TAU / maxf(1.0, _companions.size())
		var spot := player.position + Vector2(cos(angle) * 14.0, sin(angle) * 8.0 - 10.0)
		w.position = w.position.lerp(spot, minf(1.0, delta * 4.0))
		i += 1


func _add_character(cid: String, pos: Vector2) -> void:
	var info: Dictionary = run["characters"][cid]
	var color: Color = Tiles.CHARACTER_COLORS[cid]
	var shadow := Sprite2D.new()
	shadow.texture = Tiles.shadow()
	shadow.position = pos + Vector2(0, 1)
	shadow.z_index = -1
	_room_root.add_child(shadow)
	var holder := Node2D.new()
	holder.position = pos
	var body := Art.character(cid)
	holder.add_child(body)
	holder.add_child(Tiles.light(color, 0.7, 0.45))
	if cid == "shadow":
		holder.scale = Vector2(1.15, 1.15)
	_room_root.add_child(holder)
	_float(holder, 1.5)
	sfx.loop_at(holder, "hum_" + cid, -21.0, 170.0)
	_interactables.append({"type": "character", "id": cid, "node": holder, "body": body,
		"label": "[E] Talk to %s" % info["name"]})


func _portrait(it: Dictionary) -> Texture2D:
	var body = it.get("body")
	if body is AnimatedSprite2D:
		return (body as AnimatedSprite2D).sprite_frames.get_frame_texture("idle", 0)
	if body is Sprite2D:
		return (body as Sprite2D).texture
	return null


func _float(node: Node2D, amount: float) -> void:
	var base_y := node.position.y
	var tw := node.create_tween().set_loops()
	tw.tween_property(node, "position:y", base_y - amount, 1.4).set_trans(Tween.TRANS_SINE)
	tw.tween_property(node, "position:y", base_y + amount * 0.5, 1.4).set_trans(Tween.TRANS_SINE)


func _sparkles(color: Color, amount: int, radius: float) -> CPUParticles2D:
	var p := CPUParticles2D.new()
	p.texture = Tiles.dot()
	p.amount = amount
	p.lifetime = 1.6
	p.emission_shape = CPUParticles2D.EMISSION_SHAPE_SPHERE
	p.emission_sphere_radius = radius
	p.gravity = Vector2(0, -8)
	p.initial_velocity_min = 2.0
	p.initial_velocity_max = 6.0
	p.scale_amount_min = 0.5
	p.scale_amount_max = 1.0
	var ramp := Gradient.new()
	ramp.set_color(0, Color(color.r, color.g, color.b, 0.0))
	ramp.set_color(1, Color(color.r, color.g, color.b, 0.0))
	ramp.add_point(0.3, Color(color.r, color.g, color.b, 0.9))
	p.color_ramp = ramp
	return p


func _burst(pos: Vector2, color: Color) -> void:
	var p := _sparkles(color, 40, 4.0)
	p.position = pos
	p.one_shot = true
	p.explosiveness = 0.95
	p.initial_velocity_min = 25.0
	p.initial_velocity_max = 60.0
	p.gravity = Vector2(0, 20)
	p.z_index = 9
	_room_root.add_child(p)
	p.emitting = true
	get_tree().create_timer(2.0).timeout.connect(p.queue_free)


func _add_atmosphere(pal: Array) -> void:
	var quality := Prefs.quality()  # 0 low, 1 medium, 2 high
	if quality >= 1:
		_add_fog(pal)
	_add_motes(pal, [12, 40, 80][quality])
	_add_weather(_mood, pal, quality)


## Each mood has its own weather: rain in sad rooms, embers in angry ones, fireflies in happy
## ones, rising sparks in the heart.
func _add_weather(mood: String, pal: Array, quality: int) -> void:
	var p := CPUParticles2D.new()
	p.texture = Tiles.dot()
	p.emission_shape = CPUParticles2D.EMISSION_SHAPE_RECTANGLE
	var unshaded := CanvasItemMaterial.new()
	unshaded.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	p.material = unshaded
	p.z_index = 7
	var ramp := Gradient.new()
	var accent: Color = pal[3]
	match mood:
		"sad":
			var streak := Image.create(1, 6, false, Image.FORMAT_RGBA8)
			streak.fill(Color.WHITE)
			p.texture = ImageTexture.create_from_image(streak)
			p.amount = [24, 70, 130][quality]
			p.lifetime = 0.7
			p.position = Vector2(W * T / 2.0, -10)
			p.emission_rect_extents = Vector2(W * T / 2.0 + 30, 4)
			p.direction = Vector2(0.15, 1)
			p.spread = 3.0
			p.gravity = Vector2(0, 0)
			p.initial_velocity_min = 220.0
			p.initial_velocity_max = 260.0
			p.particle_flag_align_y = true
			var rain := accent.lerp(Color(0.75, 0.85, 1.0), 0.6)
			ramp.set_color(0, Color(rain, 0.35))
			ramp.set_color(1, Color(rain, 0.2))
		"angry":
			p.amount = [10, 28, 50][quality]
			p.lifetime = 3.0
			p.position = Vector2(W * T / 2.0, H * T + 4)
			p.emission_rect_extents = Vector2(W * T / 2.0, 4)
			p.direction = Vector2(0, -1)
			p.spread = 25.0
			p.gravity = Vector2(6, -18)
			p.initial_velocity_min = 15.0
			p.initial_velocity_max = 40.0
			p.scale_amount_min = 0.4
			p.scale_amount_max = 1.0
			ramp.set_color(0, Color(1.0, 0.75, 0.3, 0.9))
			ramp.set_color(1, Color(0.8, 0.1, 0.05, 0.0))
		"happy":
			p.amount = [6, 16, 30][quality]
			p.lifetime = 5.0
			p.preprocess = 5.0
			p.position = Vector2(W * T / 2.0, H * T / 2.0)
			p.emission_rect_extents = Vector2(W * T / 2.0 - 20, H * T / 2.0 - 20)
			p.direction = Vector2(0, -1)
			p.spread = 180.0
			p.gravity = Vector2.ZERO
			p.initial_velocity_min = 2.0
			p.initial_velocity_max = 7.0
			p.scale_amount_min = 0.5
			p.scale_amount_max = 0.9
			ramp.set_color(0, Color(1.0, 0.9, 0.5, 0.0))
			ramp.add_point(0.3, Color(1.0, 0.9, 0.5, 0.9))
			ramp.add_point(0.6, Color(1.0, 0.85, 0.4, 0.2))
			ramp.add_point(0.8, Color(1.0, 0.9, 0.5, 0.8))
			ramp.set_color(ramp.get_point_count() - 1, Color(1.0, 0.9, 0.5, 0.0))
		"heart":
			p.amount = [8, 20, 36][quality]
			p.lifetime = 4.0
			p.preprocess = 4.0
			p.position = Vector2(W * T / 2.0, H * T * 0.6)
			p.emission_rect_extents = Vector2(60, 20)
			p.direction = Vector2(0, -1)
			p.spread = 20.0
			p.gravity = Vector2(0, -6)
			p.initial_velocity_min = 4.0
			p.initial_velocity_max = 10.0
			ramp.set_color(0, Color(1.0, 0.6, 0.7, 0.8))
			ramp.set_color(1, Color(1.0, 0.8, 0.9, 0.0))
		_:
			p.queue_free()
			return
	p.color_ramp = ramp
	_room_root.add_child(p)


func _add_fog(pal: Array) -> void:
	var fog := ColorRect.new()
	fog.size = Vector2(W * T, H * T)
	fog.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var m := _shader_material(FOG_SHADER)
	var fog_color: Color = pal[3]
	m.set_shader_parameter("tint", Color(fog_color.r, fog_color.g, fog_color.b, 0.18))
	fog.material = m
	fog.z_index = 8
	_room_root.add_child(fog)


func _add_motes(pal: Array, amount: int) -> void:
	var motes := CPUParticles2D.new()
	motes.texture = Tiles.dot()
	motes.amount = amount
	motes.lifetime = 7.0
	motes.preprocess = 7.0
	motes.emission_shape = CPUParticles2D.EMISSION_SHAPE_RECTANGLE
	motes.emission_rect_extents = Vector2(W * T / 2.0, H * T / 2.0)
	motes.position = Vector2(W * T / 2.0, H * T / 2.0)
	motes.gravity = Vector2(0, -3)
	motes.initial_velocity_min = 1.0
	motes.initial_velocity_max = 4.0
	motes.direction = Vector2(0, -1)
	motes.spread = 180.0
	motes.scale_amount_min = 0.4
	motes.scale_amount_max = 1.0
	var c: Color = pal[3]
	var ramp := Gradient.new()
	ramp.set_color(0, Color(c.r, c.g, c.b, 0.0))
	ramp.set_color(1, Color(c.r, c.g, c.b, 0.0))
	ramp.add_point(0.5, Color(c.r, c.g, c.b, 0.6))
	motes.color_ramp = ramp
	motes.z_index = 7
	_room_root.add_child(motes)


# ---------------------------------------------------------------------- frame
func _process(delta: float) -> void:
	_time += delta
	for c in _candles:
		var l: PointLight2D = c["light"]
		if _blackout:
			l.energy = 0.0
			continue
		if c.get("screen", false):
			# a screen: steady, with sudden cuts and brightness jumps
			var cut := 1.0 if fmod(_time * 1.7 + c["phase"], 3.0) > 0.12 else 0.35
			l.energy = (0.6 + 0.15 * sin(floor(_time * 6.0 + c["phase"]) * 12.9898)) * cut
		else:
			l.energy = 0.75 + sin(_time * 7.0 + c["phase"]) * 0.08 + sin(_time * 13.0 + c["phase"] * 2.0) * 0.05

	_music_timer -= delta
	if _music_timer <= 0.0:
		_music_timer = 2.5
		_poll_music()
	if not _paused and not _transitioning and player != null and not rooms.is_empty():
		_whisper_timer -= delta * (2.0 if light < SHADOW_BELOW else 1.0)  # the dark whispers more
		if _whisper_timer <= 0.0:
			_whisper_timer = randf_range(28.0, 50.0)
			_whisper()
	_shake = maxf(0.0, _shake - delta * 2.5)
	var shake_on := 1.0 if Prefs.get_value("screen_shake", true) else 0.0
	# the camera breathes slowly (part of "screen shake", for people sensitive to motion)
	var breath := Vector2(sin(_time * 0.37) * 0.7, sin(_time * 0.53) * 0.5) * shake_on
	_camera.offset = Vector2(randf_range(-1, 1), randf_range(-1, 1)) * _shake * 4.0 * shake_on + breath
	# zoom in a little while someone is talking to you
	var z := lerpf(_camera.zoom.x, _zoom_target, minf(1.0, delta * 3.0))
	_camera.zoom = Vector2(z, z)
	_camera.position = _camera.position.lerp(_cam_target, minf(1.0, delta * 3.0))
	if player != null:
		for r in _reactive:
			var node: CanvasItem = r[0]
			if not is_instance_valid(node):
				continue
			var near := clampf(1.0 - player.position.distance_to(r[1]) / 44.0, 0.0, 1.0)
			node.modulate = node.modulate.lerp(Color(1, 1, 1).lerp(Color(1.8, 1.65, 1.4), near), minf(1.0, delta * 6.0))
	if _post:
		var close := 0.0
		if _stalker != null and is_instance_valid(_stalker) and player != null:
			close = clampf(1.0 - _stalker.position.distance_to(player.position) / 100.0, 0.0, 1.0)
		_vignette.set_shader_parameter("aberration", close * close * 1.6)

	if player == null or rooms.is_empty():
		return
	_update_markers()
	if _paused or _transitioning:
		return
	_update_light(delta)
	_move_companions(delta)
	if ui.is_busy():
		return
	_check_cold_flames()

	_guide_timer -= delta
	if _guide_timer <= 0.0:
		_guide_timer = 0.16
		var target = _guide_target()
		if target != null and player.position.distance_to(target) > 28.0:
			_guide_mote(target)

	if player.velocity.length() > 20.0:
		_step_timer -= delta
		if _step_timer <= 0.0:
			sfx.step({"abstract": "soft", "interior": "wood"}.get(Art.style(), ""))
			_step_timer = 0.32
	else:
		_step_timer = 0.0

	var best: Dictionary = {}
	var best_d := INTERACT_RANGE
	for it in _interactables:
		if not is_instance_valid(it["node"]):
			continue
		var d := player.position.distance_to((it["node"] as Node2D).position)
		if d < best_d:
			best_d = d
			best = it
	if best != _focus:
		_focus = best
		ui.set_prompt(best.get("label", ""))


## Where the next step of the objective is, in this room: an item, the lock, the altar or a door.
func _guide_target() -> Variant:
	var state: Dictionary = run["state"]
	var stage := mini((state["solved"] as Dictionary).size(), 3) + 1
	var target_room := ""
	if stage == 4:
		target_room = "r9"
	else:
		var mem := "m%d" % stage
		if (state["inventory"] as Array).has(mem):
			target_room = "r%d" % (3 * (stage - 1))
		else:
			for id in rooms:
				if rooms[id].get("memory") == mem:
					target_room = id
	if room_id == target_room:
		for it in _interactables:
			if it["type"] in ["memory", "lock", "altar", "scene"] and is_instance_valid(it["node"]):
				return (it["node"] as Node2D).position
		return null
	var step := _first_step(room_id, target_room)
	if step == "":
		return null
	var tiles: Array = _door_tiles(step)
	var c := Vector2.ZERO
	for cell in tiles:
		c += _cell_pos(cell)
	return c / tiles.size()


## The first door to take from one room to reach another, through open doors only.
func _first_step(from: String, to: String) -> String:
	var first := {from: ""}
	var queue := [from]
	while not queue.is_empty():
		var id: String = queue.pop_front()
		if id == to:
			return first[id]
		for d in rooms[id]["exits"]:
			var e: Dictionary = rooms[id]["exits"][d]
			var nxt: String = e["to"]
			if e["locked"] or first.has(nxt):
				continue
			first[nxt] = d if id == from else first[id]
			queue.append(nxt)
	return ""


## One mote of the guiding thread: drifts from you toward the goal and fades.
func _guide_mote(target: Vector2) -> void:
	var mote := Sprite2D.new()
	mote.texture = Tiles.dot()
	mote.scale = Vector2(1.2, 1.2)
	var mat := CanvasItemMaterial.new()
	mat.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	mat.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	mote.material = mat
	mote.modulate = Color(1.0, 0.85, 0.5, 0.0)
	mote.z_index = 6
	var dir := (target - player.position).normalized()
	mote.position = player.position + Vector2(0, -6) + dir * 10.0 + Vector2(randf_range(-3, 3), randf_range(-3, 3))
	_room_root.add_child(mote)
	var travel := minf(70.0, player.position.distance_to(target) - 10.0)
	var tw := mote.create_tween().set_parallel()
	tw.tween_property(mote, "position", mote.position + dir * travel, 1.2).set_trans(Tween.TRANS_SINE)
	tw.tween_property(mote, "modulate:a", 0.75, 0.3)
	tw.chain().tween_property(mote, "modulate:a", 0.0, 0.6)
	tw.chain().tween_callback(mote.queue_free)


func _update_markers() -> void:
	var holding := _holding_current_memory()
	var pulse := 0.55 + 0.45 * sin(_time * 3.0)
	for m in _door_markers:
		var node: Label = m["node"]
		if not is_instance_valid(node):
			continue
		var near := player.position.distance_to(m["center"]) < 70.0
		node.text = "%s  %s" % [m["arrow"], m["name"]] if near else m["arrow"]
		var lock_ready: bool = holding and _lock_blockers.has(m["dir"])
		if lock_ready:
			node.label_settings.font_color = Color(1.0, 0.85, 0.4, pulse)
		elif not m["seen"]:
			node.label_settings.font_color = Color(1, 1, 1, 0.45 + 0.4 * pulse)
		else:
			node.label_settings.font_color = Color(0.7, 0.68, 0.8, 0.85 if near else 0.35)
	# the lock glows brighter once you carry what it wants
	for it in _interactables:
		if it["type"] == "lock" and it.has("glow") and is_instance_valid(it["glow"]):
			(it["glow"] as PointLight2D).energy = (0.6 + 0.5 * sin(_time * 4.0)) if holding else 0.5


func _update_light(delta: float) -> void:
	if scene_active:
		return
	var room: Dictionary = rooms[room_id]
	var in_heart: bool = room["role"] == "heart"
	var near_candle := false
	for c in _candles:
		if player.position.distance_to(c["pos"]) < CANDLE_RANGE:
			near_candle = true
	if near_candle and not _blackout:
		light = minf(100.0, light + CANDLE_REFILL_PER_SEC * delta * (0.6 if _cold_room else 1.0))
	elif not in_heart and not ui.is_busy():
		var helped := maxf(0.4, 1.0 - 0.25 * _companions.size())  # companions share their light
		if run["state"].get("gentle", false):
			helped *= 0.5
		light = maxf(0.0, light - DRAIN_PER_SEC * (1.0 + 0.3 * (int(room["act"]) - 1)) * helped * delta)

	player.set_light_strength(light / 100.0)
	ui.set_light(light)
	var fear := clampf((SHADOW_BELOW - light) / SHADOW_BELOW, 0.0, 1.0)
	var dread_target := 0.0
	if _stalker != null and is_instance_valid(_stalker):
		_stalker.light = light
		dread_target = [0.25, 0.55, 1.0, 0.1][_stalker.mode]
	_dread = lerpf(_dread, dread_target, minf(1.0, delta * 2.0))
	_vignette.set_shader_parameter("fear", fear)
	_vignette.set_shader_parameter("dread", _dread)
	sfx.set_fear(maxf(fear, _dread * 0.8))
	sfx.set_tension(fear, _dread)

	if in_heart:
		return
	if light < SHADOW_BELOW and _stalker == null and not run["state"].get("gentle", false):
		_stalker_timer -= delta
		if _stalker_timer <= 0.0:
			_spawn_stalker()
	elif _stalker != null and not _stalker.forced_hunt:
		_stalker.speed = 20.0 + (SHADOW_BELOW - light) * 1.1
		if light > SHADOW_LEAVES_ABOVE:
			_despawn_stalker()
	if light <= 0.0 and not _transitioning:
		_on_caught()


func _spawn_stalker() -> void:
	# it enters from the doorway farthest from you
	var best := Vector2.ZERO
	var best_d := -1.0
	for d in rooms[room_id]["exits"]:
		var tiles: Array = _door_tiles(d)
		var p := _cell_pos(tiles[0])
		var dist := p.distance_to(player.position)
		if dist > best_d:
			best_d = dist
			best = p
	_stalker = ShadowStalker.new()
	# one step inside the doorway, so it never starts inside a wall or a locked gate
	_stalker.position = best.move_toward(Vector2(W * T, H * T) / 2.0, T * 1.5)
	_stalker.target = player
	for c in _candles:
		_stalker.candles.append(c["pos"])
	_stalker.caught.connect(_on_caught)
	_stalker.mode_changed.connect(_on_shadow_mode)
	_stalker.light = light
	_shadow_mode = ShadowStalker.Mode.WANDER
	_room_root.add_child(_stalker)
	sfx.loop_at(_stalker, "shadow_breath", -4.0, 260.0)
	sfx.play("whisper", -6.0, 0.1)
	ui.toast("Something is following you. Find a candle.", Color(0.8, 0.6, 1.0))


## A big moment lands: the world freezes for a heartbeat (hit-stop) and the controller rumbles.
func impact(freeze: float, rumble: float) -> void:
	if Prefs.get_value("rumble", true):
		for pad in Input.get_connected_joypads():
			Input.start_joy_vibration(pad, rumble * 0.6, rumble, 0.25 + rumble * 0.2)
	if freeze <= 0.0 or not Prefs.get_value("screen_shake", true):
		return
	Engine.time_scale = 0.05
	await get_tree().create_timer(freeze, true, false, true).timeout  # real time, not game time
	Engine.time_scale = 1.0


# ---------------------------------------------------------------------- scenes
func _add_scene_trigger(room: Dictionary, sc: Dictionary) -> void:
	var kind := String(sc.get("kind", ""))
	var center := Vector2(W * T / 2.0, H * T / 2.0)
	var pos := center + Vector2(0, 34) if room.get("character") else center
	var color := Color(1.0, 0.85, 0.6)
	var node: Node2D
	match kind:
		"arcade":
			node = GlowObjects.arcade_cabinet(color, Vector2.ZERO)
		"playlist":
			node = GlowObjects.record_player(color, Vector2.ZERO)
		"names":
			node = GlowObjects.mirror_frame(color, Vector2.ZERO)
		"clock":
			node = GlowObjects.calendar_page(Color(1.0, 0.5, 0.5), Vector2.ZERO, true)
		_:
			node = GlowObjects.screen(color, Vector2.ZERO)
			node.scale = Vector2(0.55, 0.55)
	node.position = pos
	node.add_child(Tiles.light(color, 0.55, 0.7))
	_room_root.add_child(node)
	_float(node, 1.0)
	_interactables.append({"type": "scene", "id": room["id"], "node": node, "label": SCENE_PROMPTS.get(kind, "[E]")})


func _start_scene(rid: String) -> void:
	if _scene != null and is_instance_valid(_scene):
		return
	var sc = rooms[rid].get("scene")
	if not (sc is Dictionary) or not SCENE_SCRIPTS.has(String(sc.get("kind", ""))):
		player.frozen = false
		return
	var kind := String(sc["kind"])
	for it in _interactables.duplicate():
		if it.get("type") == "scene" and it.get("id") == rid:
			if is_instance_valid(it["node"]):
				(it["node"] as Node2D).queue_free()
			_interactables.erase(it)
	_focus = {}
	ui.set_prompt("")
	var s: MazeScene = SCENE_SCRIPTS[kind].new()
	s.world = self
	s.data = sc
	s.room_id = rid
	add_child(s)
	_scene = s
	s.finished.connect(_on_scene_finished.bind(rid, kind))
	s.aborted.connect(_on_scene_aborted.bind(rid))
	s.begin()
	scene_active = s.overlay_mode
	player.frozen = s.overlay_mode


func _on_scene_finished(result: Dictionary, rid: String, kind: String) -> void:
	scene_active = false
	_scene = null
	var res := await Brain.post("/scene", {"room": rid, "result": result})
	rooms[rid]["scene"] = null
	if res.has("error"):
		player.frozen = ui.is_busy()
		return
	run["state"]["inventory"] = res.get("inventory", run["state"]["inventory"])
	if res.has("objective"):
		ui.set_objective(res["objective"])
	if res.has("character"):
		var cid := String(res["character"])
		run["characters"][cid]["trust"] = int(res.get("trust", 0))
		var choices: Dictionary = run.get("choices", {})
		choices[kind] = {"answer": res.get("answer", "")}
		run["choices"] = choices
		ui.toast("%s will remember that." % run["characters"][cid]["name"], Tiles.CHARACTER_COLORS.get(cid, Color.WHITE))
		_refresh_companions()
	_refresh_inventory()
	if kind == "mirror":
		_open_final_choice()
		return
	if res.has("memory"):
		var mem: Dictionary = res["memory"]
		sfx.play("pickup", -4.0)
		add_light(35.0)
		_burst(player.position, Color(1.0, 0.85, 0.5))
		ui.open_memory(mem["name"], mem["text"])  # closing it unfreezes you
		_speak(String(mem["text"]), "narrator")
		return
	player.frozen = ui.is_busy()


func _on_scene_aborted(rid: String) -> void:
	scene_active = false
	_scene = null
	player.frozen = false
	var sc = rooms[rid].get("scene")
	if room_id == rid and sc is Dictionary and TRIGGERED_SCENES.has(String(sc.get("kind", ""))):
		_add_scene_trigger(rooms[rid], sc)  # step back in whenever you're ready


## Empty the room of its objects and writing (a scene is about to fill it with its own).
func clear_props() -> void:
	for r in _reactive:
		var node: CanvasItem = r[0]
		if is_instance_valid(node):
			var tw := node.create_tween()
			tw.tween_property(node, "modulate:a", 0.0, 0.8)
			tw.tween_callback(node.queue_free)
	_reactive.clear()
	for c in _room_root.get_children():
		if c is Label and c.z_index == -2:  # wall writing
			c.create_tween().tween_property(c, "modulate:a", 0.0, 0.8)


## Lights out (the 03:00 scene): the room goes black and the candles stop helping.
func blackout(on: bool) -> void:
	_blackout = on
	if _ambient and is_instance_valid(_ambient):
		create_tween().tween_property(_ambient, "color", Color(0.03, 0.03, 0.05) if on else _ambient_base,
			0.4 if on else 2.0)


## Call the Shadow into the room now. Forced: the chase (it hunts, never flees, ignores candles).
func summon_shadow(forced: bool = false) -> void:
	if run["state"].get("gentle", false):
		return
	_despawn_stalker()
	_spawn_stalker()
	if forced and _stalker:
		_stalker.forced_hunt = true
		_stalker.candles.clear()
		_stalker.speed = 58.0  # slower than you (86): you can outrun it, not outwait it


## Something wrong happens in a hall you've been in before: a blackout with your own shape behind
## you, footsteps that aren't yours, or your name.
func _hall_scare() -> void:
	if run["state"].get("gentle", false) or _time - _last_scare < 50.0:
		return
	_last_scare = _time
	await get_tree().create_timer(randf_range(2.0, 5.0)).timeout
	if _transitioning or ui.is_busy() or scene_active:
		return
	match randi() % 3:
		0:
			var ghost := Art.character("player")
			ghost.material = Art.silhouette_material(Color(0.7, 0.15, 0.2))
			ghost.position = (player.position + Vector2(0, 26)).clamp(Vector2(24, 24), Vector2(296, 140))
			if _ambient:
				_ambient.color = Color(0.02, 0.02, 0.03)
			_room_root.add_child(ghost)
			sfx.play("whisper", -6.0, 0.1)
			await get_tree().create_timer(0.45).timeout
			if is_instance_valid(ghost):
				ghost.queue_free()
			if _ambient and not _blackout:
				_ambient.color = _ambient_base
		1:
			var behind := AudioStreamPlayer2D.new()
			behind.bus = "SFX"
			behind.position = player.position + Vector2(0, 40)
			_room_root.add_child(behind)
			for i in 4:
				behind.stream = sfx._load("step_%d" % (i % 4))
				behind.play()
				await get_tree().create_timer(0.38).timeout
			behind.queue_free()
		2:
			var who := String(run.get("player_name", "")).split(" ")[0]
			if who != "":
				_speak(who, "whisper")
				if Prefs.get_value("subtitles", true):
					ui.toast("(someone says your name)", Color(0.6, 0.6, 0.75))


## Clear warnings as the Shadow changes its mind.
func _on_shadow_mode(mode: int) -> void:
	var was := _shadow_mode
	_shadow_mode = mode
	match mode:
		ShadowStalker.Mode.STALK:
			sfx.play("whisper", -10.0, 0.1)
		ShadowStalker.Mode.HUNT:
			sfx.play("whisper", -2.0, 0.05)
			_subliminal()
			impact(0.0, 0.4)
			ui.toast("It's hunting you. Get to a light.", Color(0.8, 0.6, 1.0))
			_shake = maxf(_shake, 0.25)
		ShadowStalker.Mode.FLEE:
			if was == ShadowStalker.Mode.STALK or was == ShadowStalker.Mode.HUNT:  # only when it breaks off
				ui.toast("It shrinks from the light.", Color(1.0, 0.85, 0.6))


func _despawn_stalker() -> void:
	if _stalker and is_instance_valid(_stalker):
		var s := _stalker
		s.set_physics_process(false)  # fading away, it can't catch you any more
		var tw := s.create_tween()
		tw.tween_property(s, "modulate:a", 0.0, 0.8)
		tw.tween_callback(s.queue_free)
	_stalker = null


func _on_caught() -> void:
	if _transitioning:
		return
	if Brain.health.get("story_mode", false):
		# Story mode: the Shadow can't take you. It passes through, and your light steadies.
		_despawn_stalker()
		light = maxf(light, SHADOW_LEAVES_ABOVE + 5.0)
		ui.toast("The Shadow passes through you, and lets you be.", Color(0.8, 0.6, 1.0))
		return
	_transitioning = true
	player.frozen = true
	_despawn_stalker()
	sfx.play("caught", 0.0)
	impact(0.12, 0.9)
	_shake = 1.0
	var flash := create_tween()
	flash.tween_property(_fade_rect, "color", Color(0.25, 0.0, 0.1, 1.0), 0.5)
	await flash.finished
	light = 45.0
	var stage := mini((run["state"]["solved"] as Dictionary).size(), 2) + 1
	var hub := "r%d" % (3 * (stage - 1))
	_fade_rect.color = Color(0, 0, 0, 1)
	await _enter_room(hub, "")
	ui.toast("The Shadow dragged you back. Keep your light alive.", Color(0.8, 0.6, 1.0))
	player.frozen = false
	_transitioning = false


func _holding_current_memory() -> bool:
	var stage := mini((run["state"]["solved"] as Dictionary).size(), 2) + 1
	return (run["state"]["inventory"] as Array).has("m%d" % stage)


func add_light(amount: float) -> void:
	light = clampf(light + amount, 0.0, 100.0)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("cancel") and not ui.is_busy() and not _transitioning:
		_toggle_pause()
		get_viewport().set_input_as_handled()
		return
	if _paused:
		if event is InputEventKey and event.pressed and (event as InputEventKey).physical_keycode == KEY_Q:
			quit_requested.emit()
		return
	if event.is_action_pressed("interact") and not _focus.is_empty() and not ui.is_busy() and not _transitioning:
		_interact(_focus)
		get_viewport().set_input_as_handled()


func _toggle_pause() -> void:
	_paused = not _paused
	player.frozen = _paused
	ui.show_pause(_paused)


func _interact(it: Dictionary) -> void:
	player.frozen = true
	ui.set_prompt("")
	if it.has("call"):  # things a scene put in the room (its doors, say)
		(it["call"] as Callable).call(it)
		return
	match it["type"]:
		"character":
			_talking_to = it["id"]
			var info: Dictionary = run["characters"][_talking_to]
			var met: bool = info.get("met", false)
			var opening: String = info["opening_line"] if not met else "You came back."
			var effects := {"shadow": "shake", "child": "wave"}
			var effect: String = effects.get(_talking_to, "")
			var face := _portrait(it)
			var face_color: Color = Tiles.CHARACTER_COLORS[_talking_to]
			if _talking_to == "shadow" and Art.player_portrait():
				face = Art.player_portrait()  # the Shadow wears your face
				face_color = Color(0.75, 0.55, 1.0)
			ui.open_dialogue(info["name"], Tiles.CHARACTER_COLORS[_talking_to], face, opening, effect, 0.0)
			_focus_camera((it["node"] as Node2D).position)
			ui.set_trust(int(info.get("trust", 0)))
			sfx.set_voice_cold(int(info.get("trust", 0)) <= -2)
			if not met:
				_voice_line(opening, _talking_to)
			ui.set_portrait_color(face_color)
		"lock":
			if not _holding_current_memory():
				sfx.play("wrong", -8.0)
				ui.toast("The lock is cold. It wants the memory hidden in this part of the maze.")
				player.frozen = false
				return
			var puzzle: Dictionary = run["puzzles"][it["id"]]
			ui.open_puzzle(puzzle["question"], puzzle["options"], String(puzzle.get("mode", "choice")))
			_focus = it
		"secret":
			var res := await Brain.post("/secret", {"secret": it["id"]})
			if res.has("error"):
				ui.toast(res["error"])
				player.frozen = false
				return
			var found: Array = run["state"].get("secrets_found", [])
			if not found.has(it["id"]):
				found.append(it["id"])
			run["state"]["secrets_found"] = found
			_burst((it["node"] as Node2D).position, Color(0.7, 0.85, 1.0))
			(it["node"] as Node2D).queue_free()
			_interactables.erase(it)
			_focus = {}
			sfx.play("pickup", -2.0)
			add_light(20.0)
			var secret: Dictionary = res.get("secret", {})
			ui.open_memory("%s  (%d of %d)" % [secret.get("name", ""), int(res.get("found", 1)),
				int(res.get("total", 3))], String(secret.get("text", "")))
		"memory":
			var res := await Brain.post("/pickup", {"memory": it["id"]})
			if res.has("error"):
				ui.toast(res["error"])
				player.frozen = false
				return
			run["state"]["inventory"] = res["inventory"]
			if res.has("objective"):
				ui.set_objective(res["objective"])
			var mem: Dictionary = run["memories"][it["id"]]
			var pos := (it["node"] as Node2D).position
			(it["node"] as Node2D).queue_free()
			_interactables.erase(it)
			_focus = {}
			_burst(pos, Color(1.0, 0.85, 0.5))
			sfx.play("pickup", -4.0)
			_shake = 0.3
			add_light(35.0)
			_refresh_inventory()
			ui.open_memory(mem["name"], mem["text"])
			_speak(String(mem["text"]), "narrator")
			memory_picked.emit(String(it["id"]))
		"altar":
			var mirror = rooms[room_id].get("scene")
			if mirror is Dictionary and mirror.get("kind") == "mirror":
				_start_scene(room_id)  # first, the mirror shows you what you said
				return
			_open_final_choice()
		"scene":
			_start_scene(String(it["id"]))


func _open_final_choice() -> void:
	player.frozen = true
	var names: Array = []
	for m in run["state"]["inventory"]:
		names.append("Leave behind: " + String(run["memories"][m]["name"]))
	names.append("Keep everything")
	ui.open_choice(run["final_question"], names)
	_speak(String(run["final_question"]), "narrator")


func _refresh_inventory() -> void:
	var names: Array = []
	for m in run["state"]["inventory"]:
		names.append(run["memories"][m]["name"])
	ui.set_inventory(names)


# ---------------------------------------------------------------------- responses
func _on_said(text: String) -> void:
	sfx.stop_voice()
	ui.dialogue_thinking()
	var who := _talking_to
	var start := await Brain.post("/talk/start", {"character": who, "text": text,
		"voice": Prefs.get_value("voices", true)}, 15.0)
	if start.has("error"):
		ui.dialogue_begin_reply()
		ui.dialogue_append("(The figure flickers. Something went wrong.)")
		ui.dialogue_reply_done(0)
		return
	var since := 0
	var started := false
	var out: Dictionary = {}
	var deadline := Time.get_ticks_msec() + 120000
	while Time.get_ticks_msec() < deadline:
		out = await Brain.get_json("/talk/poll?id=%s&since=%d" % [start["id"], since], 10.0)
		var showing := ui.is_busy() and _talking_to == who
		for s in out.get("sentences", []):
			since += 1
			if not showing:
				continue  # they walked away: the reply still counts, it just isn't shown
			if not started:
				ui.dialogue_begin_reply()
				started = true
			var duration := 0.0
			var voice = s.get("voice")
			if voice is Dictionary and voice.get("path"):
				duration = sfx.queue_voice(String(voice["path"]))
			ui.dialogue_append(String(s["text"]), duration)
		if out.get("done", false) or (out.has("error") and not out.has("sentences")):
			break
		await get_tree().create_timer(0.12).timeout
	var res = out.get("result")
	if not (res is Dictionary):
		if not started:
			ui.dialogue_begin_reply()
			ui.dialogue_append("(The figure flickers and says nothing.)")
		ui.dialogue_reply_done(0)
		return
	run["characters"][who]["met"] = true
	run["characters"][who]["trust"] = res["trust"]
	var change := int(res["trust_change"])
	if change > 0:
		add_light(8.0)
	elif change < 0:
		add_light(-6.0)
	if res.has("objective"):
		ui.set_objective(res["objective"])
	ui.set_trust(int(res["trust"]))
	sfx.set_voice_cold(int(res["trust"]) <= -2)
	ui.dialogue_reply_done(change)
	_refresh_companions()
	if res.get("gentle", false):
		_set_gentle()
	if String(res.get("support", "")) != "":
		ui.show_caption(String(res["support"]), 12.0, true)  # shown even with captions off


## Voice a line in the background and play it if the conversation is still open.
func _voice_line(text: String, speaker: String) -> void:
	if not Prefs.get_value("voices", true):
		return
	var res := await Brain.post("/voice", {"text": text, "speaker": speaker}, 20.0)
	if res.get("path") and ui.is_busy() and not sfx.is_speaking():
		sfx.queue_voice(String(res["path"]))


## Somewhere in the dark, a voice reads one of your own things back to you.
func _whisper() -> void:
	var lines: Array = run.get("whispers", [])
	if lines.is_empty() or ui.is_busy() or run["state"].get("gentle", false):
		return
	var text := String(lines[randi() % lines.size()])
	var id := room_id
	if Prefs.get_value("subtitles", true):
		ui.toast("(a whisper)  %s" % text, Color(0.6, 0.6, 0.75))
	if not Prefs.get_value("voices", true):
		return
	var res := await Brain.post("/voice", {"text": text, "speaker": "whisper"}, 20.0)
	var path = res.get("path")
	if path == null or id != room_id or not FileAccess.file_exists(String(path)):
		return
	var stream := AudioStreamWAV.load_from_file(String(path))
	if stream == null:
		return
	var p := AudioStreamPlayer2D.new()
	p.stream = stream
	p.bus = "Voice"
	p.volume_db = -3.0
	p.max_distance = 400.0
	# from whichever corner is farthest from you
	var corners := [Vector2(20, 20), Vector2(300, 20), Vector2(20, 150), Vector2(300, 150)]
	corners.sort_custom(func(a, b): return a.distance_to(player.position) > b.distance_to(player.position))
	p.position = corners[0]
	_room_root.add_child(p)
	p.finished.connect(p.queue_free)
	p.play()


## A real thing flashes on the screen for a split second (with "Flashes" on).
func _subliminal() -> void:
	var lines: Array = run.get("whispers", [])
	if lines.is_empty() or not Prefs.get_value("flashes", true) or run["state"].get("gentle", false):
		return
	ui.flash_word(String(lines[randi() % lines.size()]))


## Ask the brain which of your songs should be playing (it downloads them in the background).
func _poll_music() -> void:
	if _polling_music:
		return
	_polling_music = true
	var res := await Brain.get_json("/music", 3.0)
	_polling_music = false
	if res.get("path") is String and String(res["path"]) != "":
		sfx.set_song(String(res["path"]))


## Lean the camera in towards a conversation (between you and who you're talking to).
func _focus_camera(at: Vector2) -> void:
	var home := Vector2(W * T / 2.0, (H * T - T) / 2.0)
	var mid := (player.position + at) / 2.0
	_cam_target = Vector2(clampf(mid.x, home.x - 24, home.x + 24), clampf(mid.y, home.y - 8, home.y + 8))
	_zoom_target = 2.35


func _unfocus_camera() -> void:
	_cam_target = Vector2(W * T / 2.0, (H * T - T) / 2.0)
	_zoom_target = 2.0


func _on_dialogue_closed() -> void:
	_unfocus_camera()
	sfx.set_voice_cold(false)
	sfx.stop_voice()
	player.frozen = false


func _on_puzzle_chosen(index: int) -> void:
	_submit_answer({"choice": index})


func _on_puzzle_ordered(order: Array) -> void:
	_submit_answer({"order": order})


func _submit_answer(answer: Dictionary) -> void:
	var lock: Dictionary = _focus
	var res := await Brain.post("/answer", {"puzzle": lock["id"]}.merged(answer))
	if res.get("needs_memory", false) and _holding_current_memory():
		# The brain lost track of a memory you're holding (it restarted from an older save, say):
		# tell it again and retry, instead of leaving you stuck at the lock.
		var mem := "m%d" % (mini((run["state"]["solved"] as Dictionary).size(), 2) + 1)
		await Brain.post("/pickup", {"memory": mem})
		res = await Brain.post("/answer", {"puzzle": lock["id"]}.merged(answer))
	if res.has("error"):
		ui.show_puzzle_result(false, -1, res["error"])
		return
	if res.get("needs_memory", false):
		ui.show_puzzle_result(false, -1, res["line"])
		return
	var correct: bool = res["correct"]
	ui.show_puzzle_result(correct, int(res["answer"]), res["line"])
	if res.has("objective"):
		ui.set_objective(res["objective"])
	var d: String = lock["dir"]
	rooms[room_id]["exits"][d]["locked"] = false
	run["state"]["solved"][lock["id"]] = correct
	sfx.play("unlock" if correct else "wrong", -2.0)
	impact(0.07 if correct else 0.04, 0.6 if correct else 0.3)
	add_light(30.0 if correct else 10.0)
	_shake = 0.7
	var flash := create_tween()
	var flash_a := 0.5 if Prefs.get_value("flashes", true) else 0.12
	flash.tween_property(_flash_rect, "color", Color(1, 0.95, 0.8, flash_a), 0.08)
	flash.tween_property(_flash_rect, "color", Color(1, 0.95, 0.8, 0.0), 0.6)
	var blocker: StaticBody2D = _lock_blockers.get(d)
	if blocker:
		_burst(blocker.position, Color(1.0, 0.85, 0.45))
		var tw := create_tween()
		tw.tween_property(blocker, "modulate:a", 0.0, 1.2)
		tw.tween_callback(blocker.queue_free)
		_lock_blockers.erase(d)
	_interactables.erase(lock)
	_focus = {}
	var after = rooms[room_id].get("scene")
	if after is Dictionary and after.get("kind") == "chase":
		_chase_pending = true  # starts when the lock's message is closed
	ui.minimap.setup(rooms)
	ui.minimap.refresh(run["state"]["visited"], room_id)


func _on_choice(index: int) -> void:
	var inventory: Array = run["state"]["inventory"]
	var leave = inventory[index] if index < inventory.size() else null
	ui.choice_waiting("The maze is deciding what you've become...")
	var res := await Brain.post("/finish", {"leave_behind": leave}, 180.0)
	if res.has("error"):
		ui.close_choice()
		ui.toast(res["error"])
		player.frozen = false
		return
	res["card"] = card_info(leave)
	var tw := create_tween()
	tw.tween_property(_fade_rect, "color", Color(1, 1, 1, 1), 2.5)
	await tw.finished
	ui.close_choice()
	finished.emit(res)


## What the ending screen and the memory card need to know about this journey.
func card_info(leave) -> Dictionary:
	var state: Dictionary = run["state"]
	var kept: Array = []
	for m in state["inventory"]:
		if m != leave:
			kept.append(run["memories"][m]["name"])
	var people: Array = []
	for cid in ["child", "archivist", "shadow"]:
		var c: Dictionary = run["characters"][cid]
		people.append({"name": c["name"], "trust": int(c.get("trust", 0)),
			"color": Tiles.CHARACTER_COLORS.get(cid, Color.WHITE), "id": cid})
	var truths := 0
	for p in state["solved"]:
		truths += 1 if state["solved"][p] else 0
	return {"title": run.get("title", ""), "kept": kept,
		"left": run["memories"][leave]["name"] if leave != null and run["memories"].has(leave) else "",
		"characters": people, "truths": truths, "truths_total": (run.get("puzzles", {}) as Dictionary).size(),
		"secrets": (state.get("secrets_found", []) as Array).size(),
		"date": Time.get_date_string_from_system(), "starring": run.get("starring", []),
		"player_name": run.get("player_name", "")}


# ---------------------------------------------------------------------- testing
## Start a room's scene (used by the automatic screenshot test).
func debug_scene(rid: String) -> MazeScene:
	if room_id != rid:
		await debug_goto(rid)
	_start_scene(rid)
	return _scene


## Jump straight to a room (used by the automatic screenshot test).
func debug_goto(id: String) -> void:
	await _enter_room(id, "")
	_fade_rect.color = Color(0, 0, 0, 0)
