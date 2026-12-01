class_name LanternIcon
extends Control
## The HUD lantern: a little drawn lantern whose flame shrinks, reddens and gutters as light runs out.

var level := 1.0  # 0..1
var _t := 0.0


func _ready() -> void:
	custom_minimum_size = Vector2(26, 34)
	size = custom_minimum_size
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _process(delta: float) -> void:
	_t += delta
	queue_redraw()


func _draw() -> void:
	var frame := Color(0.75, 0.66, 0.5, 0.9)
	var c := Vector2(13, 19)
	# handle and cap
	draw_arc(Vector2(13, 6), 4.0, PI, TAU, 10, frame, 1.2)
	draw_rect(Rect2(6, 8, 14, 3), frame)
	# glass
	draw_rect(Rect2(7, 11, 12, 16), Color(0.12, 0.1, 0.16, 0.65))
	draw_rect(Rect2(7, 11, 12, 16), frame, false, 1.0)
	draw_rect(Rect2(6, 27, 14, 3), frame)
	# flame
	var low := level < 0.25
	var flicker := sin(_t * 9.0) * 0.08 + sin(_t * 23.0) * (0.12 if low else 0.04)
	var h := lerpf(2.0, 11.0, level) * (1.0 + flicker)
	var col := Color(1.0, 0.35, 0.25).lerp(Style.AMBER, clampf(level * 1.4, 0.0, 1.0))
	if level > 0.01:
		draw_circle(c + Vector2(0, 4), 7.0 * maxf(level, 0.3), Color(col.r, col.g, col.b, 0.18))
		var pts := PackedVector2Array([
			c + Vector2(0, 5 - h), c + Vector2(3, 3), c + Vector2(0, 6), c + Vector2(-3, 3)])
		draw_colored_polygon(pts, col)
		draw_circle(c + Vector2(0, 3.5), 1.4, Color(1, 0.97, 0.85, 0.9))
