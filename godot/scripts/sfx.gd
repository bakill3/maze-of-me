class_name Sfx
extends Node
## Sound: one-shot effects, crossfading mood ambience, the low-light heartbeat, spoken voices,
## your own songs (muffled "as remembered" until the heart), adaptive layers that rise with danger,
## and looping sounds placed in the room.

signal voice_finished

const DIR := "res://assets/sfx/"

var _ambient: Array[AudioStreamPlayer] = []
var _ambient_index := 0
var _ambient_mood := ""
var _heart: AudioStreamPlayer
var _voice: AudioStreamPlayer
var _cache: Dictionary = {}
var _pool: Array[AudioStreamPlayer] = []
var _songs: Array[AudioStreamPlayer] = []
var _song_index := 0
var _song_path := ""
var _song_clear := false
var _ducked := false
var _pulse: AudioStreamPlayer
var _tension: AudioStreamPlayer
const SONG_DB := -9.0


func _ready() -> void:
	for i in 2:
		var p := AudioStreamPlayer.new()
		p.volume_db = -80.0
		p.bus = "Music"
		add_child(p)
		_ambient.append(p)
	_heart = AudioStreamPlayer.new()
	_heart.stream = _looped("heartbeat")
	_heart.volume_db = -80.0
	_heart.bus = "SFX"
	add_child(_heart)
	_voice = AudioStreamPlayer.new()
	_voice.volume_db = 2.0
	_voice.bus = "Voice"
	_voice.finished.connect(_on_voice_done)
	add_child(_voice)
	for i in 6:
		var p := AudioStreamPlayer.new()
		p.bus = "SFX"
		add_child(p)
		_pool.append(p)
	for i in 2:
		var s := AudioStreamPlayer.new()
		s.bus = "Remembered"
		s.volume_db = -80.0
		add_child(s)
		_songs.append(s)
	_pulse = _layer("stem_pulse")
	_tension = _layer("stem_tension")


func _layer(name: String) -> AudioStreamPlayer:
	var p := AudioStreamPlayer.new()
	p.stream = _looped(name)
	p.volume_db = -80.0
	p.bus = "Music"
	add_child(p)
	return p


func _load(name: String) -> AudioStream:
	if not _cache.has(name):
		var path := DIR + name + ".wav"
		_cache[name] = load(path) if ResourceLoader.exists(path) else null
	return _cache[name]


func _looped(name: String) -> AudioStream:
	var s = _load(name)
	if s is AudioStreamWAV:
		s = (s as AudioStreamWAV).duplicate()
		s.loop_mode = AudioStreamWAV.LOOP_FORWARD
		s.loop_begin = 0
		s.loop_end = int(s.get_length() * s.mix_rate)
	return s


## Play a one-shot effect. pitch_spread adds a little random variation so repeats don't sound robotic.
func play(name: String, volume_db: float = 0.0, pitch_spread: float = 0.0) -> void:
	var s := _load(name)
	if s == null:
		return
	for p in _pool:
		if not p.playing:
			p.stream = s
			p.volume_db = volume_db
			p.pitch_scale = 1.0 + randf_range(-pitch_spread, pitch_spread)
			p.play()
			return


## A footstep on this kind of floor: "soft", "wood", or "" (stone).
func step(surface: String = "") -> void:
	var name := ("step_%s_%d" % [surface, randi() % 4]) if surface != "" else ("step_%d" % (randi() % 4))
	if _load(name) == null:
		name = "step_%d" % (randi() % 4)
	play(name, -14.0, 0.12)


## Interface sounds (focus, select, back).
func ui(name: String) -> void:
	play(name, -6.0, 0.03)


## One of your songs, from the file the brain downloaded. Crossfades from the previous one.
func set_song(path: String) -> void:
	if path == _song_path or path.is_empty() or not FileAccess.file_exists(path):
		return
	var bytes := FileAccess.get_file_as_bytes(path)
	if bytes.is_empty():
		return
	var stream := AudioStreamMP3.new()
	stream.data = bytes
	stream.loop = true
	_song_path = path
	var old := _songs[_song_index]
	_song_index = 1 - _song_index
	var fresh := _songs[_song_index]
	fresh.stream = stream
	fresh.bus = "Music" if _song_clear else "Remembered"
	fresh.volume_db = -40.0
	fresh.play()
	var tw := create_tween().set_parallel()
	tw.tween_property(fresh, "volume_db", _song_db(), 3.0)
	tw.tween_property(old, "volume_db", -60.0, 3.0)
	tw.chain().tween_callback(old.stop)


func _song_db() -> float:
	return SONG_DB - 10.0 if _ducked else SONG_DB


## Clear (at the heart) or muffled, as if remembered (everywhere else).
func set_song_clear(clear: bool) -> void:
	_song_clear = clear
	for s in _songs:
		s.bus = "Music" if clear else "Remembered"


## The adaptive layers: a pulse that rises as the light fails, a trembling high layer as the
## Shadow comes close. 0 = silent, 1 = full.
func set_tension(fear: float, dread: float) -> void:
	_set_layer(_pulse, fear, -15.0)
	_set_layer(_tension, dread, -14.0)


func _set_layer(p: AudioStreamPlayer, amount: float, loud_db: float) -> void:
	if p == null or p.stream == null:
		return
	if amount < 0.02:
		if p.playing:
			p.volume_db = move_toward(p.volume_db, -80.0, 0.8)
			if p.volume_db <= -79.0:
				p.stop()
		return
	if not p.playing:
		p.volume_db = -60.0
		p.play()
	p.volume_db = lerpf(p.volume_db, lerpf(-40.0, loud_db, amount), 0.08)


## A looping sound placed on something in the room (a flame, a character, the Shadow).
func loop_at(parent: Node2D, name: String, volume_db: float, max_distance: float) -> AudioStreamPlayer2D:
	var s := _looped(name)
	if s == null:
		return null
	var p := AudioStreamPlayer2D.new()
	p.stream = s
	p.volume_db = volume_db
	p.max_distance = max_distance
	p.attenuation = 1.6
	p.bus = "SFX"
	parent.add_child(p)
	p.play.call_deferred(randf() * 1.5)  # different start points, so loops don't pulse together
	return p


## Voice reverb for the size of the room (0 small .. 1 vast).
func set_voice_room(size: float) -> void:
	var idx := AudioServer.get_bus_index("Voice")
	if idx < 0 or AudioServer.get_bus_effect_count(idx) < 1:
		return
	var verb := AudioServer.get_bus_effect(idx, 0) as AudioEffectReverb
	if verb:
		verb.room_size = size
		verb.wet = 0.06 + size * 0.16


## A character who has turned cold sounds a little broken.
func set_voice_cold(on: bool) -> void:
	var idx := AudioServer.get_bus_index("Voice")
	if idx >= 0 and AudioServer.get_bus_effect_count(idx) >= 2:
		AudioServer.set_bus_effect_enabled(idx, 1, on)


## Crossfade to the ambient loop for a mood ("happy", "sad", "angry", "neutral", "heart").
func ambient(mood: String) -> void:
	if mood == _ambient_mood:
		return
	_ambient_mood = mood
	var old := _ambient[_ambient_index]
	_ambient_index = 1 - _ambient_index
	var fresh := _ambient[_ambient_index]
	fresh.stream = _looped("ambient_" + mood)
	fresh.volume_db = -40.0
	fresh.play()
	var tw := create_tween().set_parallel()
	tw.tween_property(fresh, "volume_db", -13.0, 2.5)
	tw.tween_property(old, "volume_db", -60.0, 2.5)
	tw.chain().tween_callback(old.stop)


## 0 = calm, 1 = pounding. Driven by how little light is left.
func set_fear(amount: float) -> void:
	if amount <= 0.01:
		if _heart.playing:
			_heart.stop()
		return
	if not _heart.playing:
		_heart.play()
	_heart.volume_db = lerpf(-30.0, -4.0, amount)
	_heart.pitch_scale = lerpf(0.85, 1.35, amount)


## Play a WAV file from disk (the brain writes spoken lines there). Returns its length, or 0.
func voice(path: String) -> float:
	if path.is_empty() or not FileAccess.file_exists(path):
		return 0.0
	var stream := AudioStreamWAV.load_from_file(path)
	if stream == null:
		return 0.0
	_voice.stream = stream
	_voice.play()
	_duck(true)
	return stream.get_length()


var _voice_queue: Array = []  # [AudioStreamWAV]: clips waiting to be spoken, in order


## Queue a spoken clip after the ones already playing. Returns its length (0 if unreadable).
func queue_voice(path: String) -> float:
	if path.is_empty() or not FileAccess.file_exists(path):
		return 0.0
	var stream := AudioStreamWAV.load_from_file(path)
	if stream == null:
		return 0.0
	if _voice.playing:
		_voice_queue.append(stream)
	else:
		_voice.stream = stream
		_voice.play()
		_duck(true)
	return stream.get_length()


func _on_voice_done() -> void:
	if not _voice_queue.is_empty():
		_voice.stream = _voice_queue.pop_front()
		_voice.play()
		return
	voice_finished.emit()
	_duck(false)


func stop_voice() -> void:
	_voice_queue.clear()
	if _voice.playing:
		_voice.stop()
		_duck(false)


func is_speaking() -> bool:
	return _voice.playing


func _duck(on: bool) -> void:
	_ducked = on
	var target := -22.0 if on else -13.0
	var p := _ambient[_ambient_index]
	if p.playing:
		create_tween().tween_property(p, "volume_db", target, 0.4)
	var song := _songs[_song_index]
	if song.playing:
		create_tween().tween_property(song, "volume_db", _song_db(), 0.4)
