class_name MazeScene
extends Node
## Base for the scripted set pieces (story/scenes.py decides which ones a journey gets and fills
## them with the player's data). A scene either covers the screen (an "overlay": the world's
## dangers pause) or plays out in the room itself. It ends with finish(result) or abort().

signal finished(result: Dictionary)
signal aborted

var world: World
var data: Dictionary = {}
var room_id := ""
var overlay_mode := true  # covers the screen; the lantern and the Shadow wait
var can_abort := true  # Esc steps out (the scene stays, to be played later)
var root: Control
var _layer: CanvasLayer
var _done := false


## Start the scene. Override.
func begin() -> void:
	pass


func make_overlay(bg := Color(0.01, 0.01, 0.02, 0.97)) -> Control:
	_layer = CanvasLayer.new()
	_layer.layer = 15
	add_child(_layer)
	root = Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.theme = Style.make_theme()
	root.mouse_filter = Control.MOUSE_FILTER_STOP
	_layer.add_child(root)
	var back := ColorRect.new()
	back.color = bg
	back.set_anchors_preset(Control.PRESET_FULL_RECT)
	back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(back)
	root.modulate.a = 0.0
	create_tween().tween_property(root, "modulate:a", 1.0, 0.5)
	return root


func text(parent: Node, s: String, kind: String, px: int, color: Color, pos: Vector2, width: float = 640.0,
		centered: bool = true) -> Label:
	var l := Style.label(s, kind, px, color, 600 if kind == "maze" else 500)
	l.position = pos
	l.size = Vector2(width, px * 2.2)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	if centered:
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	parent.add_child(l)
	return l


## A character's question with buttons. Returns the index of the answer.
func ask(question: String, options: Array, speaker: String = "") -> int:
	var box := VBoxContainer.new()
	box.position = Vector2(60, 250)
	box.size = Vector2(520, 90)
	box.add_theme_constant_override("separation", 10)
	(root if root else world.ui).add_child(box)
	var q := Style.label(question, "maze", 17, Color(0.95, 0.88, 1.0), 600)
	q.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	q.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	q.custom_minimum_size = Vector2(520, 0)
	box.add_child(q)
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 12)
	box.add_child(row)
	var picked := [-1]
	for i in options.size():
		var b := Button.new()
		b.text = String(options[i])
		b.pressed.connect(func(): picked[0] = i)
		row.add_child(b)
	if row.get_child_count() > 0:
		(row.get_child(0) as Button).grab_focus.call_deferred()
	speak(question, speaker)
	while picked[0] < 0 and not _done:
		await get_tree().process_frame
	box.queue_free()
	return picked[0]


func speak(line: String, speaker: String) -> void:
	if world and speaker != "" and line != "":
		world._speak(line, speaker)


func finish(result: Dictionary = {}) -> void:
	if _done:
		return
	_done = true
	if root:
		var tw := create_tween()
		tw.tween_property(root, "modulate:a", 0.0, 0.4)
		await tw.finished
	finished.emit(result)
	queue_free()


func abort() -> void:
	if _done:
		return
	_done = true
	aborted.emit()
	queue_free()


func _input(event: InputEvent) -> void:
	if overlay_mode and can_abort and event.is_action_pressed("cancel"):
		get_viewport().set_input_as_handled()
		abort()
