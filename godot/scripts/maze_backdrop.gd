class_name MazeBackdrop
extends Control
## The title screen's living background: a maze that draws itself wall by wall in the dark,
## lit by a lantern glow that drifts and flickers, with two layers of fog moving at different speeds.

const COLS := 32
const ROWS := 18
const STEP := 20.0
const FOG_SHADER := """
shader_type canvas_item;
uniform float speed = 0.02;
uniform float scale = 3.0;
uniform vec4 tint : source_color = vec4(0.5, 0.45, 0.75, 0.10);
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
void fragment() {
	vec2 uv = UV * scale + vec2(TIME * speed * 4.0, TIME * speed);
	float n = noise(uv) * 0.6 + noise(uv * 2.1 + 3.0) * 0.4;
	COLOR = vec4(tint.rgb, tint.a * smoothstep(0.3, 0.9, n));
}
"""

var _walls: Array = []  # [Vector2 a, Vector2 b]
var _shown := 0.0
var _t := 0.0
var _glow: TextureRect


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_generate()
	_glow = TextureRect.new()
	_glow.texture = Tiles.light_texture()
	_glow.size = Vector2(420, 420)
	_glow.modulate = Color(1.0, 0.75, 0.45, 0.22)
	_glow.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var add := CanvasItemMaterial.new()
	add.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	_glow.material = add
	add_child(_glow)
	var layers := [0.012, 0.025] if Prefs.quality() > 0 else [0.015]
	for i in layers.size():
		var fog := ColorRect.new()
		fog.set_anchors_preset(Control.PRESET_FULL_RECT)
		fog.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var s := Shader.new()
		s.code = FOG_SHADER
		var m := ShaderMaterial.new()
		m.shader = s
		m.set_shader_parameter("speed", layers[i])
		m.set_shader_parameter("scale", 2.5 + i * 2.0)
		fog.material = m
		add_child(fog)


## A random perfect maze (depth-first), kept as a list of wall segments in drawing order.
func _generate() -> void:
	var rng := RandomNumberGenerator.new()
	rng.randomize()
	var open := {}  # "x,y,d" for removed walls
	var seen := {Vector2i(0, 0): true}
	var stack := [Vector2i(0, 0)]
	var dirs := [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]
	while not stack.is_empty():
		var c: Vector2i = stack.back()
		var options: Array = []
		for d in dirs:
			var n: Vector2i = c + d
			if n.x >= 0 and n.y >= 0 and n.x < COLS and n.y < ROWS and not seen.has(n):
				options.append(n)
		if options.is_empty():
			stack.pop_back()
			continue
		var nxt: Vector2i = options[rng.randi() % options.size()]
		open["%d,%d,%d,%d" % [mini(c.x, nxt.x), mini(c.y, nxt.y), int(nxt.x != c.x), int(nxt.y != c.y)]] = true
		seen[nxt] = true
		stack.append(nxt)
	var origin := Vector2(320, 180) - Vector2(COLS, ROWS) * STEP / 2.0
	for y in ROWS:
		for x in COLS:
			var p := origin + Vector2(x, y) * STEP
			if x < COLS - 1 and not open.has("%d,%d,1,0" % [x, y]):
				_walls.append([p + Vector2(STEP, 0), p + Vector2(STEP, STEP)])
			if y < ROWS - 1 and not open.has("%d,%d,0,1" % [x, y]):
				_walls.append([p + Vector2(0, STEP), p + Vector2(STEP, STEP)])
	# draw from the centre outwards, like the maze is growing out of the dark
	var centre := Vector2(320, 180)
	_walls.sort_custom(func(a, b): return (a[0] as Vector2).distance_to(centre) < (b[0] as Vector2).distance_to(centre))


func _process(delta: float) -> void:
	_t += delta
	_shown = minf(_walls.size(), _shown + delta * 140.0)
	# the lantern drifts slowly through the maze and flickers
	var drift := Vector2(sin(_t * 0.13) * 170.0, sin(_t * 0.21 + 1.0) * 70.0)
	var flicker := 0.2 + sin(_t * 7.0) * 0.015 + sin(_t * 13.0) * 0.01
	_glow.position = Vector2(320, 190) + drift - _glow.size / 2.0
	_glow.modulate.a = flicker
	queue_redraw()


func _draw() -> void:
	var lantern := _glow.position + _glow.size / 2.0 if _glow else Vector2(320, 180)
	var count := int(_shown)
	for i in count:
		var a: Vector2 = _walls[i][0]
		var b: Vector2 = _walls[i][1]
		var near := clampf(1.0 - a.distance_to(lantern) / 260.0, 0.0, 1.0)
		var fresh := clampf((_shown - i) / 40.0, 0.0, 1.0)  # newest walls fade in
		var col := Color(0.42, 0.37, 0.62).lerp(Color(1.0, 0.82, 0.58), near * 0.6)
		col.a = (0.34 + near * 0.6) * fresh
		draw_line(a, b, col, 2.0)
