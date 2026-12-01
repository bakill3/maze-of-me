extends Node
## Player settings (autoload "Prefs"), saved in user://settings.cfg, separate from journeys.
## Brain-side settings (AI model, data sources, Story mode) live in the brain's settings.json.

signal changed(key: String)

const PATH := "user://settings.cfg"
const BUSES := ["Music", "Voice", "SFX"]
const QUALITY := {"low": 0, "medium": 1, "high": 2}
const RESOLUTIONS := ["1280x720", "1600x900", "1920x1080", "2560x1440"]
const DEFAULTS := {
	"master_volume": 1.0,
	"music_volume": 0.8,
	"voice_volume": 1.0,
	"sfx_volume": 0.8,
	"voices": true,  # spoken lines on/off
	"subtitles": true,  # room captions on/off (dialogue text always shows)
	"text_speed": 1.0,  # typing speed when there's no voice to follow
	"text_scale": 1.0,
	"colorblind": false,
	"screen_shake": true,
	"flashes": true,
	"quality": "medium",
	"fullscreen": false,
	"resolution": "1280x720",
	"keys": {},  # action -> physical keycode, for rebinding
	"art_style": "",  # "" = default (light and silhouette)
	"rumble": true,  # controller vibration on big moments
}

var values: Dictionary = {}
var quality_override := -1  # for measuring presets without touching the player's setting


func _ready() -> void:
	_make_buses()
	var cfg := ConfigFile.new()
	if cfg.load(PATH) == OK:
		for key in DEFAULTS:
			if cfg.has_section_key("prefs", key):
				values[key] = cfg.get_value("prefs", key)
	GameInput.setup()
	apply_all()


func get_value(key: String, fallback = null):
	return values.get(key, DEFAULTS.get(key, fallback))


func set_value(key: String, value) -> void:
	values[key] = value
	_apply(key)
	save()
	changed.emit(key)


func reset() -> void:
	values.clear()
	apply_all()
	save()


func save() -> void:
	var cfg := ConfigFile.new()
	for key in values:
		cfg.set_value("prefs", key, values[key])
	cfg.save(PATH)


func quality() -> int:
	if quality_override >= 0:
		return quality_override
	var forced := OS.get_environment("MAZE_QUALITY")  # low / medium / high, for testing
	if QUALITY.has(forced):
		return QUALITY[forced]
	return QUALITY.get(String(get_value("quality")), 1)


func apply_all() -> void:
	for key in DEFAULTS:
		_apply(key)


func _make_buses() -> void:
	for name in BUSES:
		_ensure_bus(name, "Master")
	# Songs from your life are heard as if through a wall: muffled and roomy (clear at the heart).
	var remembered := _ensure_bus("Remembered", "Music")
	if AudioServer.get_bus_effect_count(remembered) == 0:
		var lp := AudioEffectLowPassFilter.new()
		lp.cutoff_hz = 1300.0
		AudioServer.add_bus_effect(remembered, lp)
		var verb := AudioEffectReverb.new()
		verb.room_size = 0.7
		verb.wet = 0.3
		verb.dry = 0.8
		AudioServer.add_bus_effect(remembered, verb)
	# Voices: a room reverb sized to each room, and a lo-fi edge for characters who've turned cold.
	var voice := AudioServer.get_bus_index("Voice")
	if AudioServer.get_bus_effect_count(voice) == 0:
		var room := AudioEffectReverb.new()
		room.room_size = 0.4
		room.wet = 0.12
		room.dry = 1.0
		room.damping = 0.6
		AudioServer.add_bus_effect(voice, room)
		var edge := AudioEffectDistortion.new()
		edge.mode = AudioEffectDistortion.MODE_LOFI
		edge.drive = 0.3
		edge.post_gain = -3.0
		AudioServer.add_bus_effect(voice, edge)
		AudioServer.set_bus_effect_enabled(voice, 1, false)


func _ensure_bus(name: String, send: String) -> int:
	var idx := AudioServer.get_bus_index(name)
	if idx == -1:
		AudioServer.add_bus()
		idx = AudioServer.bus_count - 1
		AudioServer.set_bus_name(idx, name)
		AudioServer.set_bus_send(idx, send)
	return idx


func _set_volume(bus: String, linear: float) -> void:
	var idx := AudioServer.get_bus_index(bus)
	if idx >= 0:
		AudioServer.set_bus_volume_db(idx, linear_to_db(maxf(linear, 0.0001)))
		AudioServer.set_bus_mute(idx, linear <= 0.001)


func _apply(key: String) -> void:
	var v = get_value(key)
	match key:
		"master_volume":
			_set_volume("Master", float(v))
		"music_volume":
			_set_volume("Music", float(v))
		"voice_volume":
			_set_volume("Voice", float(v))
		"sfx_volume":
			_set_volume("SFX", float(v))
		"fullscreen":
			if DisplayServer.get_name() != "headless":
				DisplayServer.window_set_mode(
					DisplayServer.WINDOW_MODE_FULLSCREEN if v else DisplayServer.WINDOW_MODE_WINDOWED)
		"resolution":
			if DisplayServer.get_name() != "headless" and not get_value("fullscreen"):
				var parts := String(v).split("x")
				if parts.size() == 2:
					DisplayServer.window_set_size(Vector2i(int(parts[0]), int(parts[1])))
		"keys":
			for action in (v as Dictionary):
				GameInput.rebind(action, int(v[action]))
