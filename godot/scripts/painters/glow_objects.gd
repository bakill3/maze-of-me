class_name GlowObjects
extends RefCounted
## The "glowing life objects" of the light-and-silhouette style: things from a life (a screen,
## records, calendar pages, an arcade cabinet, shelves, a bed, a mirror) drawn as luminous outlines.
## They ignore the darkness (unshaded), cast a little light, and some of them move.

static var _unshaded: CanvasItemMaterial


static func _mat() -> CanvasItemMaterial:
	if _unshaded == null:
		_unshaded = CanvasItemMaterial.new()
		_unshaded.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	return _unshaded


static func _line(parent: Node2D, pts: Array, color: Color, width: float = 1.3, closed: bool = false) -> Line2D:
	if closed and pts.size() >= 3:  # closed shapes are softly filled, not just outlined
		var fill := Polygon2D.new()
		fill.polygon = PackedVector2Array(pts)
		fill.color = Color(color.r, color.g, color.b, 0.16)
		fill.material = _mat()
		parent.add_child(fill)
	var l := Line2D.new()
	var packed := PackedVector2Array(pts)
	if closed:
		packed.append(pts[0])
	l.points = packed
	l.width = width
	l.default_color = color
	l.joint_mode = Line2D.LINE_JOINT_ROUND
	l.material = _mat()
	parent.add_child(l)
	return l


static func _rect(parent: Node2D, pos: Vector2, size: Vector2, color: Color, width: float = 1.0) -> Line2D:
	return _line(parent, [pos, pos + Vector2(size.x, 0), pos + size, pos + Vector2(0, size.y)], color, width, true)


static func _circle(parent: Node2D, c: Vector2, r: float, color: Color, width: float = 1.0) -> Line2D:
	var pts: Array = []
	for i in 20:
		pts.append(c + Vector2.from_angle(TAU * i / 20.0) * r)
	return _line(parent, pts, color, width, true)


static func _glow(parent: Node2D, pos: Vector2, color: Color, scale: float = 0.5, energy: float = 0.6) -> PointLight2D:
	var l := Tiles.light(color, scale, energy)
	l.position = pos
	parent.add_child(l)
	return l


static func _spin(node: Node2D, seconds: float) -> void:
	var tw := node.create_tween().set_loops()
	tw.tween_property(node, "rotation", TAU, seconds).from(0.0)


static func _drift(node: Node2D, amount: float, seconds: float) -> void:
	var base := node.position
	var tw := node.create_tween().set_loops()
	tw.tween_property(node, "position", base + Vector2(0, -amount), seconds).set_trans(Tween.TRANS_SINE)
	tw.tween_property(node, "position", base, seconds).set_trans(Tween.TRANS_SINE)


## Furnish a room for its theme. Objects go along the top wall and the sides, away from doors.
## Put an object in the room and make it brighten as the player passes.
static func _place(world: World, node: Node2D) -> Node2D:
	world.add_to_room(node)
	var sum := Vector2.ZERO
	var count := 0
	for c in node.get_children():
		if c is Line2D:
			for pt in (c as Line2D).points:
				sum += pt
				count += 1
	if count > 0:
		world.add_reactive(node, sum / count)
		_halo(node)
	return node


static func _centre(node: Node2D) -> Vector2:
	var sum := Vector2.ZERO
	var count := 0
	for c in node.get_children():
		if c is Line2D:
			for pt in (c as Line2D).points:
				sum += pt
				count += 1
	return node.position + (sum / count if count > 0 else Vector2.ZERO)


## A small handwritten label under an object, in its light.
static func _label(node: Node2D, text: String, color: Color) -> void:
	if text == "":
		return
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	for c in node.get_children():
		if c is Line2D:
			for pt in (c as Line2D).points:
				lo = lo.min(pt)
				hi = hi.max(pt)
	if lo.x == INF:
		return
	var l := Style.label(text, "hand", 8, Color(color.r, color.g, color.b, 0.95))
	l.label_settings.font_size = 8
	l.label_settings.outline_size = 2
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.size = Vector2(110, 12)
	l.position = Vector2((lo.x + hi.x) / 2.0 - 55, hi.y + 1)
	l.material = _mat()
	node.add_child(l)


## A soft warm glow behind an object, so it sits in light instead of floating on black.
static func _halo(node: Node2D) -> void:
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	var color := Color(1.0, 0.85, 0.6)
	for c in node.get_children():
		if c is Line2D:
			color = (c as Line2D).default_color
			for pt in (c as Line2D).points:
				lo = lo.min(pt)
				hi = hi.max(pt)
	var halo := Sprite2D.new()
	halo.texture = Tiles.light_texture()
	halo.position = (lo + hi) / 2.0
	var span := maxf(hi.x - lo.x, hi.y - lo.y) + 30.0
	halo.scale = Vector2.ONE * span / 256.0 * 1.6
	var m := CanvasItemMaterial.new()
	m.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	m.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	halo.material = m
	halo.modulate = Color(color.r, color.g, color.b, 0.22)
	halo.z_index = -1
	node.add_child(halo)
	node.move_child(halo, 0)


static func furnish(world: World, theme: String, color: Color, rng: RandomNumberGenerator,
		labels: Array = []) -> void:
	var placed: Array = []
	match theme:
		"cinema":
			placed.append(_place(world, screen(color, Vector2(160, 40))))
			for x in [112, 136, 184, 208]:
				placed.append(_place(world, seat(color, Vector2(x, 120))))
		"records":
			placed.append(_place(world, record_player(color, Vector2(56, 46))))
			for p in [Vector2(250, 50), Vector2(276, 78), Vector2(232, 118)]:
				placed.append(_place(world, vinyl(color, p, rng)))
		"calendar":
			for p in [Vector2(60, 50), Vector2(258, 46), Vector2(268, 112)]:
				placed.append(_place(world, calendar_page(color, p, rng.randf() < 0.5)))
		"arcade":
			placed.append(_place(world, arcade_cabinet(color, Vector2(52, 42))))
			placed.append(_place(world, arcade_cabinet(color, Vector2(268, 42))))
		"library":
			placed.append(_place(world, bookshelf(color, Vector2(40, 30), rng)))
			placed.append(_place(world, bookshelf(color, Vector2(248, 30), rng)))
		"bedroom":
			placed.append(_place(world, bed(color, Vector2(44, 34))))
			placed.append(_place(world, star(color, Vector2(270, 60))))
		"mirror":
			placed.append(_place(world, mirror_frame(color, Vector2(56, 50))))
			placed.append(_place(world, mirror_frame(color, Vector2(264, 50))))
		_:
			for p in [Vector2(56, 40), Vector2(264, 40)]:
				placed.append(_place(world, standing_lamp(color, p)))
	# the objects carry your real things: song titles, game hours, searches, dates
	var labelled: Array = []
	var next := 0
	for node in placed:  # one label per object, never two labels close enough to overlap
		var at: Vector2 = _centre(node)
		if next >= labels.size() or labelled.any(func(p): return absf(p.x - at.x) < 64.0 and absf(p.y - at.y) < 24.0):
			continue
		_label(node, String(labels[next]), color)
		labelled.append(at)
		next += 1
	# every object casts a little shadow at its base
	for p in {"cinema": [], "records": [Vector2(56, 58)], "arcade": [Vector2(52, 66), Vector2(268, 66)],
			"library": [Vector2(56, 70), Vector2(264, 70)], "bedroom": [Vector2(60, 58)]}.get(theme, []):
		world.add_occluder(p, Vector2(26, 6))


static func screen(color: Color, c: Vector2) -> Node2D:
	var n := Node2D.new()
	var fill := ColorRect.new()
	fill.position = c - Vector2(30, 16)
	fill.size = Vector2(60, 32)
	fill.color = Color(0.45, 0.6, 1.0, 0.18)
	fill.material = _mat()
	n.add_child(fill)
	_rect(n, c - Vector2(30, 16), Vector2(60, 32), Color(0.6, 0.75, 1.0, 0.9), 1.2)
	_line(n, [c + Vector2(-8, 16), c + Vector2(-12, 26)], color, 1.0)
	_line(n, [c + Vector2(8, 16), c + Vector2(12, 26)], color, 1.0)
	var l := _glow(n, c + Vector2(0, 30), Color(0.5, 0.65, 1.0), 1.1, 0.7)
	var tw := fill.create_tween().set_loops()  # the picture flickers like a film
	tw.tween_property(fill, "color:a", 0.32, 0.2)
	tw.tween_property(fill, "color:a", 0.12, 0.15)
	tw.tween_property(fill, "color:a", 0.24, 0.4)
	var tl := l.create_tween().set_loops()
	tl.tween_property(l, "energy", 0.9, 0.2)
	tl.tween_property(l, "energy", 0.5, 0.35)
	return n


static func seat(color: Color, c: Vector2) -> Node2D:
	var n := Node2D.new()
	_line(n, [c + Vector2(-6, 0), c + Vector2(-6, -8), c + Vector2(6, -8), c + Vector2(6, 0)], Color(color, 0.7))
	_line(n, [c + Vector2(-7, -3), c + Vector2(7, -3)], Color(color, 0.7))
	return n


static func record_player(color: Color, c: Vector2) -> Node2D:
	var n := Node2D.new()
	_rect(n, c - Vector2(16, 10), Vector2(32, 20), color, 1.0)
	var disc := Node2D.new()
	disc.position = c + Vector2(-3, 0)
	_circle(disc, Vector2.ZERO, 7.0, color, 1.0)
	_line(disc, [Vector2(0, -7), Vector2(0, -2)], Color(color, 0.6))
	n.add_child(disc)
	_spin(disc, 2.0)
	_line(n, [c + Vector2(12, -8), c + Vector2(10, 2), c + Vector2(3, 4)], color, 1.0)
	_glow(n, c, color, 0.5, 0.5)
	return n


static func vinyl(color: Color, c: Vector2, rng: RandomNumberGenerator) -> Node2D:
	var n := Node2D.new()
	n.position = c
	_circle(n, Vector2.ZERO, 6.0, Color(color, 0.85), 1.0)
	_circle(n, Vector2.ZERO, 1.5, Color(color, 0.85), 1.0)
	_line(n, [Vector2(-4, 0), Vector2(-1.5, 0)], Color(color, 0.5))
	_spin(n, rng.randf_range(3.0, 6.0))
	_drift(n, rng.randf_range(2.0, 5.0), rng.randf_range(1.5, 2.5))
	return n


static func calendar_page(color: Color, c: Vector2, circled: bool) -> Node2D:
	var n := Node2D.new()
	n.position = c
	_rect(n, Vector2(-12, -12), Vector2(24, 24), color, 1.0)
	_line(n, [Vector2(-12, -6), Vector2(12, -6)], color, 1.0)
	for i in range(1, 4):
		_line(n, [Vector2(-12 + i * 6, -6), Vector2(-12 + i * 6, 12)], Color(color, 0.4))
		_line(n, [Vector2(-12, -6 + i * 4.5), Vector2(12, -6 + i * 4.5)], Color(color, 0.4))
	if circled:
		_circle(n, Vector2(3, 3), 4.0, Color(1.0, 0.4, 0.35, 0.95), 1.0)
	n.rotation = randf_range(-0.2, 0.2)
	_drift(n, 3.0, 2.2)
	return n


static func arcade_cabinet(color: Color, c: Vector2) -> Node2D:
	var n := Node2D.new()
	_line(n, [c + Vector2(-10, 24), c + Vector2(-10, -14), c + Vector2(-6, -20), c + Vector2(10, -20),
		c + Vector2(10, 24)], color, 1.0)
	var screen_rect := ColorRect.new()
	screen_rect.position = c + Vector2(-7, -14)
	screen_rect.size = Vector2(14, 11)
	screen_rect.color = Color(color.r, color.g, color.b, 0.3)
	screen_rect.material = _mat()
	n.add_child(screen_rect)
	_rect(n, c + Vector2(-7, -14), Vector2(14, 11), color, 1.0)
	_line(n, [c + Vector2(-3, 2), c + Vector2(-3, -1)], color, 1.0)
	_circle(n, c + Vector2(4, 1), 1.5, color, 1.0)
	_glow(n, c + Vector2(0, -8), color, 0.45, 0.6)
	var tw := screen_rect.create_tween().set_loops()
	tw.tween_property(screen_rect, "color:a", 0.5, 0.5)
	tw.tween_property(screen_rect, "color:a", 0.2, 0.5)
	return n


static func bookshelf(color: Color, top_left: Vector2, rng: RandomNumberGenerator) -> Node2D:
	var n := Node2D.new()
	_rect(n, top_left, Vector2(32, 40), color, 1.0)
	for row in 3:
		var y := top_left.y + 13 + row * 13
		_line(n, [Vector2(top_left.x, y), Vector2(top_left.x + 32, y)], color, 1.0)
		var x := top_left.x + 3
		while x < top_left.x + 29:
			var h := rng.randf_range(6.0, 10.0)
			_line(n, [Vector2(x, y - 1), Vector2(x, y - h)], Color(color, 0.65), 1.0)
			x += rng.randf_range(2.5, 4.5)
	_glow(n, top_left + Vector2(16, 20), color, 0.5, 0.4)
	return n


static func bed(color: Color, top_left: Vector2) -> Node2D:
	var n := Node2D.new()
	_rect(n, top_left, Vector2(30, 22), color, 1.0)
	_rect(n, top_left + Vector2(3, 3), Vector2(10, 6), Color(color, 0.8), 1.0)
	_line(n, [top_left + Vector2(0, 11), top_left + Vector2(30, 11)], Color(color, 0.6))
	_glow(n, top_left + Vector2(15, 11), color, 0.45, 0.4)
	return n


static func star(color: Color, c: Vector2) -> Node2D:
	var n := Node2D.new()
	n.position = c
	var pts: Array = []
	for i in 10:
		var r := 6.0 if i % 2 == 0 else 2.5
		pts.append(Vector2.from_angle(-PI / 2.0 + TAU * i / 10.0) * r)
	_line(n, pts, Color(1.0, 0.9, 0.6), 1.0, true)
	_glow(n, Vector2.ZERO, Color(1.0, 0.85, 0.5), 0.4, 0.6)
	_drift(n, 4.0, 2.0)
	return n


static func mirror_frame(color: Color, c: Vector2) -> Node2D:
	var n := Node2D.new()
	var pts: Array = []
	for i in 24:
		pts.append(c + Vector2(cos(TAU * i / 24.0) * 9.0, sin(TAU * i / 24.0) * 15.0))
	_line(n, pts, color, 1.2, true)
	_line(n, [c + Vector2(-4, -6), c + Vector2(2, 2)], Color(1, 1, 1, 0.35), 1.0)
	_glow(n, c, color, 0.5, 0.5)
	return n


static func standing_lamp(color: Color, c: Vector2) -> Node2D:
	var n := Node2D.new()
	_line(n, [c + Vector2(0, 24), c + Vector2(0, -6)], Color(color, 0.8), 1.0)
	_line(n, [c + Vector2(-7, -6), c + Vector2(-4, -14), c + Vector2(4, -14), c + Vector2(7, -6)], color, 1.0, true)
	_glow(n, c + Vector2(0, -8), Color(1.0, 0.8, 0.55), 0.55, 0.6)
	return n


## The memory you're looking for: a slowly turning shard of light.
static func memory_shard(color: Color) -> Node2D:
	var n := Node2D.new()
	var inner := Polygon2D.new()
	inner.polygon = PackedVector2Array([Vector2(0, -9), Vector2(5, 0), Vector2(0, 9), Vector2(-5, 0)])
	inner.color = Color(color.r, color.g, color.b, 0.35)
	inner.material = _mat()
	n.add_child(inner)
	_line(n, [Vector2(0, -9), Vector2(5, 0), Vector2(0, 9), Vector2(-5, 0)], color, 1.2, true)
	_line(n, [Vector2(-5, 0), Vector2(5, 0)], Color(color, 0.5), 1.0)
	var tw := n.create_tween().set_loops()
	tw.tween_property(n, "scale:x", -1.0, 1.2).set_trans(Tween.TRANS_SINE)
	tw.tween_property(n, "scale:x", 1.0, 1.2).set_trans(Tween.TRANS_SINE)
	return n


## A locked gate of light bars across a doorway (width/height in pixels).
static func gate(color: Color, size: Vector2) -> Node2D:
	var n := Node2D.new()
	var bars := int(maxf(size.x, size.y) / 5.0)
	for i in bars + 1:
		var t := float(i) / bars
		if size.x >= size.y:
			_line(n, [Vector2(-size.x / 2.0 + t * size.x, -size.y / 2.0), Vector2(-size.x / 2.0 + t * size.x,
				size.y / 2.0)], color, 1.2)
		else:
			_line(n, [Vector2(-size.x / 2.0, -size.y / 2.0 + t * size.y), Vector2(size.x / 2.0,
				-size.y / 2.0 + t * size.y)], color, 1.2)
	_rect(n, -size / 2.0, size, color, 1.0)
	return n


## The heart of the maze, as a beating outline.
static func heart(color: Color) -> Node2D:
	var n := Node2D.new()
	var pts: Array = []
	for i in 32:
		var t := TAU * i / 32.0
		pts.append(Vector2(16.0 * pow(sin(t), 3), -(13.0 * cos(t) - 5.0 * cos(2 * t) - 2.0 * cos(3 * t) - cos(4 * t)))
			* 0.55)
	_line(n, pts, color, 1.4, true)
	var tw := n.create_tween().set_loops()
	tw.tween_property(n, "scale", Vector2(1.12, 1.12), 0.35).set_trans(Tween.TRANS_SINE)
	tw.tween_property(n, "scale", Vector2.ONE, 0.65).set_trans(Tween.TRANS_SINE)
	return n
