class_name AbstractPainter
extends RefCounted
## Art direction C, "light and silhouette": no tiles at all. Dark architecture with glowing rim
## lines, monoliths that throw long shadows from the lantern, floating shards, and characters as
## black silhouettes outlined in their colour.

const T := 16
const FLOOR_SHADER := """
shader_type canvas_item;
uniform vec4 base : source_color = vec4(0.13, 0.12, 0.16, 1.0);
uniform vec4 glow : source_color = vec4(0.4, 0.3, 0.6, 1.0);
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
void fragment() {
	// flagstones: each tile a slightly different shade, with a soft bevel
	vec2 tile = floor(UV * vec2(20.0, 10.0));
	vec2 g = fract(UV * vec2(20.0, 10.0));
	float shade = (hash(tile) - 0.5) * 0.05;
	float bevel = smoothstep(0.0, 0.08, g.x) * smoothstep(0.0, 0.08, g.y) * smoothstep(1.0, 0.9, g.x)
		* smoothstep(1.0, 0.9, g.y);
	float centre = 1.0 - smoothstep(0.1, 0.8, length((UV - 0.5) * vec2(1.6, 1.0)));
	vec3 col = base.rgb + shade + glow.rgb * centre * 0.12;
	col *= 0.72 + 0.28 * bevel;
	COLOR = vec4(col, 1.0);
}
"""


static func paint(world: World, room: Dictionary, mood: String, pal: Array, rng: RandomNumberGenerator,
		openings: Dictionary, walls: StaticBody2D) -> void:
	var rim: Color = pal[3]
	var W := World.W
	var H := World.H
	var floor := ColorRect.new()
	floor.size = Vector2(W * T, H * T)
	floor.z_index = -3
	floor.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var s := Shader.new()
	s.code = FLOOR_SHADER
	var m := ShaderMaterial.new()
	m.shader = s
	m.set_shader_parameter("glow", rim)
	floor.material = m
	world.add_to_room(floor)

	# walls: solid dark blocks with a glowing inner edge
	for y in H:
		for x in W:
			var cell := Vector2i(x, y)
			var edge := x == 0 or y == 0 or x == W - 1 or y == H - 1
			if not edge or openings.has(cell):
				continue
			world._add_wall_collision(walls, cell, world._cell_pos(cell), false)
			var block := ColorRect.new()
			block.position = Vector2(x * T, y * T - (T if y == 0 else 0))
			block.size = Vector2(T, T * (2 if y == 0 else 1))
			block.color = Color(0.07, 0.06, 0.1)
			block.mouse_filter = Control.MOUSE_FILTER_IGNORE
			world.add_to_room(block)
			if y == 0:
				var face := ColorRect.new()
				face.position = Vector2(x * T, 0)
				face.size = Vector2(T, T - 1)
				face.color = Color(0.11, 0.1, 0.15)
				face.mouse_filter = Control.MOUSE_FILTER_IGNORE
				world.add_to_room(face)
			var line := ColorRect.new()
			line.color = Color(rim.r, rim.g, rim.b, 0.85)
			line.mouse_filter = Control.MOUSE_FILTER_IGNORE
			if y == 0:
				line.position = Vector2(x * T, T - 1)
				line.size = Vector2(T, 1)
			elif y == H - 1:
				line.position = Vector2(x * T, y * T)
				line.size = Vector2(T, 1)
			elif x == 0:
				line.position = Vector2(T - 1, y * T)
				line.size = Vector2(1, T)
			else:
				line.position = Vector2(x * T, y * T)
				line.size = Vector2(1, T)
			world.add_to_room(line)

	# monoliths: tall dark shapes that catch the light on their edges and cast shadows
	# never on the cross of paths between the four doors (x 128-192, y 56-104), so no door is blocked
	var spots := [Vector2(56, 52), Vector2(264, 52), Vector2(72, 120), Vector2(248, 120), Vector2(104, 52),
		Vector2(216, 52), Vector2(104, 124), Vector2(216, 124)]
	var themed := String(room.get("theme", "hall")) != "hall"
	var count := (2 if themed else rng.randi_range(3, 5)) if room["role"] != "heart" else 2
	# themed rooms keep their objects at the walls, so their monoliths stand between walls and paths
	if themed:
		spots = [Vector2(104, 52), Vector2(216, 52)]  # the lower row is where cinema seats go
	if room["role"] == "heart":
		spots = [Vector2(72, 120), Vector2(248, 120)]  # the cast stands mid-room, mirrors hang above
	for i in range(spots.size() - 1, 0, -1):  # shuffle with the room's seed: no two on one spot
		var j := rng.randi_range(0, i)
		var tmp: Vector2 = spots[i]
		spots[i] = spots[j]
		spots[j] = tmp
	for i in mini(count, spots.size()):
		var c: Vector2 = spots[i]
		var size := Vector2(rng.randi_range(8, 16), rng.randi_range(18, 34))
		var stone := Polygon2D.new()
		var top := c - Vector2(size.x / 2.0, size.y)
		stone.polygon = PackedVector2Array([top, top + Vector2(size.x, 0), c + Vector2(size.x / 2.0, 0),
			c - Vector2(size.x / 2.0, 0)])
		stone.color = Color(0.09, 0.08, 0.12)
		world.add_to_room(stone)
		var lit := Polygon2D.new()  # the face turned towards the light
		lit.polygon = PackedVector2Array([top, top + Vector2(size.x * 0.45, 0), c + Vector2(-size.x * 0.05, 0),
			c - Vector2(size.x / 2.0, 0)])
		lit.color = Color(0.16, 0.14, 0.2)
		world.add_to_room(lit)
		var edge := Line2D.new()
		edge.points = PackedVector2Array([top, top + Vector2(size.x, 0), c + Vector2(size.x / 2.0, 0)])
		edge.width = 1.0
		edge.default_color = Color(rim.r, rim.g, rim.b, 0.6)
		world.add_to_room(edge)
		world.add_occluder(c - Vector2(0, 3), Vector2(size.x, 6))
		world.add_solid(c - Vector2(0, 3), Vector2(size.x, 6))  # you walk around them, not through

	GlowObjects.furnish(world, String(room.get("theme", "hall")), rim.lerp(Color(1.0, 0.85, 0.6), 0.3), rng,
		room.get("labels", []))

	# floating shards
	for i in rng.randi_range(4, 8):
		var shard := Polygon2D.new()
		var p := Vector2(rng.randf_range(30, W * T - 30), rng.randf_range(30, H * T - 30))
		var r := rng.randf_range(2.0, 4.0)
		shard.polygon = PackedVector2Array([p + Vector2(0, -r * 1.6), p + Vector2(r, 0), p + Vector2(0, r * 1.6),
			p + Vector2(-r, 0)])
		shard.color = Color(rim.r, rim.g, rim.b, 0.35)
		world.add_to_room(shard)
		world.add_reactive(shard, p)
		world._float(shard, rng.randf_range(1.0, 3.0))

	# light: floating wisps
	var wisp_spots := [Vector2i(3, 2), Vector2i(16, 2), Vector2i(3, 7), Vector2i(16, 7)]
	for i in 2:
		world._add_candle(world._cell_pos(wisp_spots[(i * 2 + rng.randi()) % wisp_spots.size()]), rng)
