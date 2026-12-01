extends Node
## Talks to the Python "brain" (server.py): starts it if needed, sends requests, stops it on quit.

signal status_changed(text: String)

# MAZE_PORT overrides the port (the walking test points it at nothing, so it can't touch a real journey).
# Demo mode (MAZE_DEMO=1) uses its own port, so it can never reach your real brain and your real data.
var PORT := int(OS.get_environment("MAZE_PORT")) if OS.get_environment("MAZE_PORT") != "" else (
	8766 if OS.get_environment("MAZE_DEMO") != "" else 8765)
# If another program holds the usual port, the brain moves 10 or 20 ports up; we look there too.
var PORTS: Array = [PORT] if OS.get_environment("MAZE_PORT") != "" else [PORT, PORT + 10, PORT + 20]
var BASE_URL := "http://127.0.0.1:%d" % PORT


## Find a Maze of Me brain on one of our ports (ready, or still starting). Points requests at it.
func _find_brain() -> bool:
	for p in PORTS:
		BASE_URL = "http://127.0.0.1:%d" % p
		var res := await _request_once(HTTPClient.METHOD_GET, "/health", null, 1.5)
		if res.get("app", "") == "maze-of-me":
			PORT = p
			health = res
			return true
	BASE_URL = "http://127.0.0.1:%d" % PORT
	return false

var server_pid := -1  # set only if this game started the server
var health: Dictionary = {}


func repo_root() -> String:
	if is_packaged():
		return packaged_home()
	# res:// is <repo>/godot/, the Python code lives one folder up.
	return ProjectSettings.globalize_path("res://").trim_suffix("/").get_base_dir()


## The packaged Windows build: MazeOfMe.exe with brain/brain.exe next to it.
func is_packaged() -> bool:
	return OS.has_feature("template") and FileAccess.file_exists(_bundled_brain())


func _bundled_brain() -> String:
	return OS.get_executable_path().get_base_dir().path_join("brain/brain.exe")


## Your data in the packaged build: a "data" folder next to the game.
func packaged_home() -> String:
	return OS.get_executable_path().get_base_dir().path_join("data")


var _restarting := false


## Send a request. If the brain we started has died, start it again and retry once.
func request(method: int, path: String, body: Variant = null, timeout: float = 60.0) -> Dictionary:
	var res := await _request_once(method, path, body, timeout)
	if res.get("unreachable", false) and server_pid > 0 and not OS.is_process_running(server_pid) 			and not _restarting:
		_restarting = true
		status_changed.emit("The brain stopped. Restarting it...")
		server_pid = -1
		var ok := await connect_brain()
		_restarting = false
		if ok:
			res = await _request_once(method, path, body, timeout)
	return res


func _request_once(method: int, path: String, body: Variant = null, timeout: float = 60.0) -> Dictionary:
	var http := HTTPRequest.new()
	http.timeout = timeout
	add_child(http)
	var data := "" if body == null else JSON.stringify(body)
	var err := http.request(BASE_URL + path, PackedStringArray(["Content-Type: application/json"]), method, data)
	if err != OK:
		http.queue_free()
		return {"error": "Couldn't send the request (%d)." % err}
	var res: Array = await http.request_completed
	http.queue_free()
	if res[0] != HTTPRequest.RESULT_SUCCESS:
		return {"error": "The brain isn't answering (%d)." % res[0], "unreachable": true}
	var json := JSON.new()  # quiet parsing: probing a port another program uses mustn't spam errors
	var parsed = json.data if json.parse((res[3] as PackedByteArray).get_string_from_utf8()) == OK else null
	if typeof(parsed) != TYPE_DICTIONARY:
		return {"error": "The brain sent something unreadable."}
	if int(res[1]) >= 400 and not parsed.has("error"):
		parsed["error"] = "HTTP %d" % res[1]
	return parsed


func get_json(path: String, timeout: float = 10.0) -> Dictionary:
	return await request(HTTPClient.METHOD_GET, path, null, timeout)


func post(path: String, body: Dictionary = {}, timeout: float = 90.0) -> Dictionary:
	return await request(HTTPClient.METHOD_POST, path, body, timeout)


var _connecting := false


## Make sure the brain is running. Returns true when it answers.
func connect_brain() -> bool:
	# Only one wake-up at a time: screens that ask while the brain is starting wait for it,
	# instead of each starting another copy (that once left 13 brains running).
	while _connecting:
		await get_tree().create_timer(0.25).timeout
	if await _find_brain() and not health.has("error"):
		return true
	_connecting = true
	var ok := await _wake()
	_connecting = false
	return ok


func _wake() -> bool:
	status_changed.emit("Waking the brain...")
	if server_pid > 0 and OS.is_process_running(server_pid):
		return await _wait_for_health()  # ours is still starting up: be patient
	if health.get("starting", false):
		return await _wait_for_health()  # a brain is starting on its own (another window started it)
	var root := repo_root()
	if is_packaged():
		DirAccess.make_dir_recursive_absolute(packaged_home())
		OS.set_environment("MAZE_HOME", packaged_home())  # the brain inherits it
		server_pid = OS.create_process(_bundled_brain(), [], false)
	else:
		var candidates := ["uv", OS.get_environment("USERPROFILE").path_join(".local/bin/uv.exe")]
		for exe in candidates:
			server_pid = OS.create_process(exe, ["run", "--project", root, root.path_join("server.py")], false)
			if server_pid > 0:
				break
	if server_pid <= 0:
		status_changed.emit("Couldn't start the brain. Open a terminal in the project and run: uv run server.py")
		return false
	return await _wait_for_health()


func _wait_for_health() -> bool:
	# The first start can take a while (refreshing your data, loading the AI).
	for i in 240:
		await get_tree().create_timer(0.5).timeout
		if await _find_brain() and not health.has("error"):
			return true
		if i == 20:
			status_changed.emit("Still waking up (refreshing your data)...")
	status_changed.emit("The brain didn't wake up. Check mazeofme.log in the project folder.")
	return false


## Stop the brain if we started it, then quit.
func quit_game() -> void:
	if server_pid > 0:
		await post("/shutdown", {}, 2.0)
		await get_tree().create_timer(0.3).timeout
		if OS.is_process_running(server_pid):
			OS.kill(server_pid)
	get_tree().quit()
