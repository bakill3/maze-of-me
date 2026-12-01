class_name InteriorPainter
extends RefCounted
## Art direction B, "rooms of your life": liminal modern interiors. Each room is a place from a life
## (hallway, bedroom, living room, study), furnished with single-colour pieces tinted by mood,
## lit by lamps and the cold flicker of screens.

const T := 16
# Kenney 1-bit sheet cells (column, row).
const BED := [Vector2i(5, 8), Vector2i(6, 8)]
const BOOKSHELF := [Vector2i(5, 6), Vector2i(6, 6)]
const SOFA := [Vector2i(14, 9), Vector2i(15, 9)]
const TV := Vector2i(16, 10)
const DESK := Vector2i(3, 8)
const MONITOR := Vector2i(14, 8)
const LAMP := Vector2i(12, 9)
const TABLE := Vector2i(2, 7)
const PLANT := Vector2i(4, 1)
const FRAMES := [Vector2i(16, 16), Vector2i(17, 16), Vector2i(18, 16)]
const CABINET := Vector2i(11, 7)

static var _flicker: Array = []


static func paint(world: World, room: Dictionary, mood: String, pal: Array, rng: RandomNumberGenerator,
		openings: Dictionary, walls: StaticBody2D) -> void:
	var accent: Color = pal[0]
	var W := World.W
	var H := World.H
	# floor: dark wooden boards
	var boards := Node2D.new()
	boards.z_index = -3
	world.add_to_room(boards)
	var wood := Color(0.24, 0.17, 0.12).lerp(accent.darkened(0.6), 0.25)
	for y in range(1, H):
		var row := ColorRect.new()
		row.position = Vector2(0, y * T)
		row.size = Vector2(W * T, T - 1)
		row.color = wood.darkened(rng.randf_range(0.0, 0.18))
		row.mouse_filter = Control.MOUSE_FILTER_IGNORE
		boards.add_child(row)
		var seam := rng.randi_range(2, 6)
		while seam < W:
			var gap := ColorRect.new()
			gap.position = Vector2(seam * T, y * T)
			gap.size = Vector2(1, T - 1)
			gap.color = wood.darkened(0.45)
			gap.mouse_filter = Control.MOUSE_FILTER_IGNORE
			boards.add_child(gap)
			seam += rng.randi_range(3, 7)
	# a rug in the middle of most rooms
	if room["role"] != "hub":
		var rug := ColorRect.new()
		rug.size = Vector2(7 * T, 4 * T)
		rug.position = Vector2(W * T / 2.0, H * T / 2.0) - rug.size / 2.0 + Vector2(0, 8)
		rug.color = accent.darkened(0.55)
		rug.color.a = 0.55
		rug.z_index = -2
		rug.mouse_filter = Control.MOUSE_FILTER_IGNORE
		world.add_to_room(rug)

	# walls: wallpaper along the top with a skirting board, thin dark walls elsewhere
	var paper := accent.darkened(0.45).lerp(Color(0.3, 0.28, 0.3), 0.4)
	for x in W:
		var cell := Vector2i(x, 0)
		if openings.has(cell):
			continue
		var band := ColorRect.new()
		band.position = Vector2(x * T, -T)
		band.size = Vector2(T, T * 2)
		band.color = paper.darkened(0.08 if x % 2 == 0 else 0.0)  # faint stripes
		band.z_index = -1
		band.mouse_filter = Control.MOUSE_FILTER_IGNORE
		world.add_to_room(band)
		var skirting := ColorRect.new()
		skirting.position = Vector2(x * T, T - 3)
		skirting.size = Vector2(T, 3)
		skirting.color = paper.darkened(0.5)
		skirting.mouse_filter = Control.MOUSE_FILTER_IGNORE
		world.add_to_room(skirting)
	for y in H:
		for x in W:
			var cell := Vector2i(x, y)
			var edge := x == 0 or y == 0 or x == W - 1 or y == H - 1
			if not edge or openings.has(cell):
				continue
			world._add_wall_collision(walls, cell, world._cell_pos(cell), true)
			if y > 0:
				var bar := ColorRect.new()
				bar.color = paper.darkened(0.55)
				bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
				if y == H - 1:
					bar.position = Vector2(x * T, y * T + T - 5)
					bar.size = Vector2(T, 5)
				elif x == 0:
					bar.position = Vector2(0, y * T)
					bar.size = Vector2(5, T)
				else:
					bar.position = Vector2(x * T + T - 5, y * T)
					bar.size = Vector2(5, T)
				world.add_to_room(bar)

	# frames hung on the wallpaper
	for x in [3, 6, 13, 16]:
		if not openings.has(Vector2i(x, 0)) and rng.randf() < 0.55:
			var f := Tiles.sprite(FRAMES[rng.randi() % FRAMES.size()], Color(0.85, 0.78, 0.62))
			f.position = Vector2(x * T + T / 2.0, 0)
			world.add_to_room(f)

	# furniture by what kind of room this is
	var furniture: Array = []  # [cell, tile x, tile y, light colour or null]
	match room["role"]:
		"hub":
			furniture = [[TABLE, 3, 2], [PLANT, 16, 2], [CABINET, 2, 7], [PLANT, 17, 7]]
		"character":
			furniture = [[BED[0], 3, 2], [BED[1], 4, 2], [CABINET, 16, 2], [TABLE, 15, 7]]
		"memory":
			if rng.randf() < 0.5:
				furniture = [[SOFA[0], 8, 7], [SOFA[1], 9, 7], [TV, 9, 2, Color(0.45, 0.6, 1.0)],
					[BOOKSHELF[0], 3, 2], [PLANT, 16, 7]]
			else:
				furniture = [[DESK, 15, 2], [MONITOR, 16, 2, Color(0.45, 0.6, 1.0)], [BOOKSHELF[0], 3, 2],
					[BOOKSHELF[1], 4, 2], [PLANT, 3, 7]]
		"heart":
			furniture = [[TABLE, 10, 2]]
	for f in furniture:
		var pos := world._cell_pos(Vector2i(f[1], f[2]))
		var sprite := Tiles.sprite(f[0], Color(0.92, 0.86, 0.74).lerp(accent, 0.2))
		sprite.position = pos
		world.add_to_room(sprite)
		world.add_occluder(pos + Vector2(0, 3), Vector2(13, 9))
		if f.size() > 3:
			_screen_light(world, pos, f[3], rng)
	# lamps: the room's safe light (they refill the lantern like candles do)
	var lamp_spots := [Vector2i(2, 2), Vector2i(17, 2), Vector2i(2, 7), Vector2i(17, 7)]
	var lamps := 2 if room["role"] != "heart" else 1
	for i in lamps:
		var cell: Vector2i = lamp_spots[(i * 3 + rng.randi()) % lamp_spots.size()]
		var pos := world._cell_pos(cell)
		var lamp := Tiles.sprite(LAMP, Color(1.0, 0.9, 0.7))
		lamp.position = pos
		world.add_to_room(lamp)
		world._add_candle_light(pos, rng)


static func _screen_light(world: World, pos: Vector2, color: Color, rng: RandomNumberGenerator) -> void:
	var l := Tiles.light(color, 0.7, 0.75)
	l.position = pos + Vector2(0, 6)
	l.shadow_enabled = Prefs.quality() >= 2
	world.add_to_room(l)
	world.flicker_light(l, rng.randf() * TAU, true)
