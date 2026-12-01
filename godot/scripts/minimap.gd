class_name Minimap
extends Control
## A tiny map of the rooms you've seen, top right.

const CELL := Vector2(14, 9)
const GAP := 4.0
const STEP := {"N": Vector2i(0, -1), "S": Vector2i(0, 1), "E": Vector2i(1, 0), "W": Vector2i(-1, 0)}

var rooms: Dictionary = {}
var visited: Array = []
var current := ""
var _grid: Dictionary = {}  # room id -> Vector2i
var _t := 0.0


func setup(room_map: Dictionary) -> void:
	rooms = room_map
	_grid.clear()
	# Lay rooms out by walking the exits from the first room.
	var queue := ["r0"]
	_grid["r0"] = Vector2i.ZERO
	while not queue.is_empty():
		var id: String = queue.pop_front()
		for d in rooms[id]["exits"]:
			var to: String = rooms[id]["exits"][d]["to"]
			if not _grid.has(to):
				_grid[to] = _grid[id] + STEP[d]
				queue.append(to)
	queue_redraw()


func refresh(visited_rooms: Array, current_room: String) -> void:
	visited = visited_rooms
	current = current_room
	queue_redraw()


func _process(delta: float) -> void:
	_t += delta
	queue_redraw()


func _draw() -> void:
	if _grid.is_empty():
		return
	var min_x := 0
	var max_x := 0
	var min_y := 0
	for p in _grid.values():
		min_x = mini(min_x, p.x)
		max_x = maxi(max_x, p.x)
		min_y = mini(min_y, p.y)
	var width := (max_x - min_x + 1) * (CELL.x + GAP)
	var origin := Vector2(size.x - width, 0)

	var known := {}
	for id in visited:
		known[id] = true
		for d in rooms[id]["exits"]:
			known[rooms[id]["exits"][d]["to"]] = true

	# parchment under the drawn rooms
	var max_y := 0
	for p in _grid.values():
		max_y = maxi(max_y, p.y)
	var paper := Rect2(origin - Vector2(6, 5), Vector2(width + 8, (max_y - min_y + 1) * (CELL.y + GAP) + 6))
	draw_rect(paper, Color(0.86, 0.79, 0.62, 0.82))
	draw_rect(paper, Color(0.45, 0.33, 0.2, 0.9), false, 1.0)
	var ink := Color(0.24, 0.16, 0.1, 0.9)

	for id in known:
		var r: Rect2 = _rect(id, origin, min_x, min_y)
		if visited.has(id):
			for d in rooms[id]["exits"]:
				var e: Dictionary = rooms[id]["exits"][d]
				var other: Rect2 = _rect(e["to"], origin, min_x, min_y)
				var col := Color(0.7, 0.12, 0.1, 0.95) if e["locked"] else ink
				draw_line(r.get_center(), other.get_center(), col, 1.5 if e["locked"] else 1.0)
	for id in known:
		var r: Rect2 = _rect(id, origin, min_x, min_y)
		var heart: bool = rooms[id]["role"] == "heart"
		if visited.has(id):
			draw_rect(r, Color(0.72, 0.62, 0.45) if not heart else Color(0.85, 0.45, 0.45))
			draw_rect(r, ink, false, 1.0)
		else:
			draw_rect(r, Color(0.86, 0.79, 0.62))
			draw_rect(r, Color(ink.r, ink.g, ink.b, 0.45), false, 1.0)
		if id == current:
			var pulse := 0.6 + 0.4 * sin(_t * 4.0)
			draw_circle(r.get_center(), 2.6, Color(0.7, 0.1, 0.08, pulse))


func _rect(id: String, origin: Vector2, min_x: int, min_y: int) -> Rect2:
	var p: Vector2i = _grid[id]
	var pos := origin + Vector2((p.x - min_x) * (CELL.x + GAP), (p.y - min_y) * (CELL.y + GAP))
	return Rect2(pos, CELL)
