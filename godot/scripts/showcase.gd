class_name Showcase
extends RefCounted
## MAZE_SHOWCASE=<folder> (always together with MAZE_DEMO=1): play a scripted tour of the game as
## the fictional persona and record short clips (PNG frames) of each moment, for the README.
## tools/make_media.py turns the frames into GIFs, stills, the banner and the social preview.
## Frames are kept in memory while recording and written afterwards, so saving never stutters.

const FPS := 12.0

var main: Node
var folder := ""


func _init(owner: Node, out: String) -> void:
	main = owner
	folder = out


func record(clip: String, seconds: float) -> void:
	var frames: Array[Image] = []
	var step := 1.0 / FPS
	var start := Time.get_ticks_msec()
	var next := 0.0
	while (Time.get_ticks_msec() - start) / 1000.0 < seconds:
		await RenderingServer.frame_post_draw
		var t := (Time.get_ticks_msec() - start) / 1000.0
		if t >= next:
			frames.append(main.get_viewport().get_texture().get_image())
			next += step
	var dir := folder.path_join(clip)
	DirAccess.make_dir_recursive_absolute(dir)
	for i in frames.size():
		frames[i].save_png(dir.path_join("%04d.png" % i))
	print("showcase: %s (%d frames)" % [clip, frames.size()])


## Hold movement keys in a pattern, like a player looking around.
func wander(moves: Array) -> void:
	for m in moves:
		Input.action_press(String(m[0]))
		await main.get_tree().create_timer(float(m[1])).timeout
		Input.action_release(String(m[0]))


func wait(seconds: float) -> void:
	await main.get_tree().create_timer(seconds).timeout
