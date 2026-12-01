class_name ShadowStalker
extends CharacterBody2D
## When your lantern runs low, the Shadow comes looking for you: a wavering, smoking shape that
## slides around obstacles, carries darkness with it, and hates candlelight.

signal caught
signal mode_changed(mode: int)

enum Mode { WANDER, STALK, HUNT, FLEE }
const STALK_DISTANCE := 56.0

const SMOKE_SHADER := """
shader_type canvas_item;
render_mode unshaded;
uniform vec4 rim : source_color = vec4(0.75, 0.5, 1.0, 1.0);
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
		mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
void fragment() {
	// the whole shape wavers, like heat over a flame
	vec2 wobble = vec2(noise(UV * 7.0 + TIME * 1.6) - 0.5, noise(UV * 7.0 - TIME * 1.3) - 0.5) * 0.06;
	vec4 c = texture(TEXTURE, UV + wobble);
	// ragged edges that crawl upwards like smoke
	float n = noise(UV * 11.0 + vec2(0.0, TIME * 2.2));
	float a = c.a * smoothstep(0.15, 0.5, n + 0.3);
	vec2 px = TEXTURE_PIXEL_SIZE;
	float edge = 0.0;
	edge = max(edge, 1.0 - texture(TEXTURE, UV + wobble + vec2(px.x, 0.0)).a);
	edge = max(edge, 1.0 - texture(TEXTURE, UV + wobble - vec2(px.x, 0.0)).a);
	edge = max(edge, 1.0 - texture(TEXTURE, UV + wobble + vec2(0.0, px.y)).a);
	edge = max(edge, 1.0 - texture(TEXTURE, UV + wobble - vec2(0.0, px.y)).a);
	float flicker = 0.8 + 0.2 * sin(TIME * 23.0) * sin(TIME * 6.0);
	vec3 col = mix(vec3(0.03, 0.0, 0.06), rim.rgb, edge * 0.9);
	COLOR = vec4(col, a * flicker);
}
"""

var target: Node2D
var candles: Array = []  # positions of the room's safe lights
var speed := 22.0
var light := 30.0  # the player's lantern, set by the world every frame
var mode := Mode.WANDER
var forced_hunt := false  # the chase: it doesn't wander, doesn't flee, doesn't stop

var _mode_time := 0.0
var _wander_to := Vector2.ZERO

var _sprite: Node2D
var _aura: PointLight2D
var _t := 0.0
var _detour := Vector2.ZERO  # sidestep direction while blocked by something
var _detour_time := 0.0


func _ready() -> void:
	motion_mode = CharacterBody2D.MOTION_MODE_FLOATING
	collision_layer = 0  # it never pushes the player; it only slides along walls and monoliths
	var shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(8, 6)
	shape.shape = rect
	add_child(shape)

	_sprite = Art.character("shadow")
	var s := Shader.new()
	s.code = SMOKE_SHADER
	var m := ShaderMaterial.new()
	m.shader = s
	_sprite.material = m
	add_child(_sprite)

	var smoke := CPUParticles2D.new()
	smoke.texture = Tiles.dot()
	smoke.amount = [6, 16, 28][Prefs.quality()]
	smoke.lifetime = 1.4
	smoke.position = Vector2(0, -6)
	smoke.emission_shape = CPUParticles2D.EMISSION_SHAPE_SPHERE
	smoke.emission_sphere_radius = 5.0
	smoke.direction = Vector2(0, -1)
	smoke.spread = 40.0
	smoke.gravity = Vector2(0, -14)
	smoke.initial_velocity_min = 2.0
	smoke.initial_velocity_max = 8.0
	smoke.scale_amount_min = 0.6
	smoke.scale_amount_max = 1.4
	var ramp := Gradient.new()
	ramp.set_color(0, Color(0.2, 0.08, 0.3, 0.7))
	ramp.set_color(1, Color(0.05, 0.0, 0.1, 0.0))
	smoke.color_ramp = ramp
	var unshaded := CanvasItemMaterial.new()
	unshaded.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	smoke.material = unshaded
	add_child(smoke)

	# A light that *subtracts*: the Shadow carries darkness with it.
	_aura = Tiles.light(Color(0.9, 0.9, 0.9), 0.8, 0.9)
	_aura.blend_mode = Light2D.BLEND_MODE_SUB
	add_child(_aura)
	modulate.a = 0.0
	create_tween().tween_property(self, "modulate:a", 1.0, 1.5)
	z_index = 4


func _physics_process(delta: float) -> void:
	if target == null:
		return
	if _t == 0.0 and target is PhysicsBody2D:
		add_collision_exception_with(target)  # it reaches you; you don't block it
	_t += delta
	var to_target := target.position - position
	var dist := to_target.length()
	_think(delta, dist)
	var dir := to_target.normalized()
	var pace := speed
	match mode:
		Mode.WANDER:  # drifting, not yet sure where you are
			if _wander_to == Vector2.ZERO or position.distance_to(_wander_to) < 8.0:
				_wander_to = Vector2(randf_range(40, 280), randf_range(40, 130))
			dir = (_wander_to - position).normalized()
			pace = speed * 0.5
		Mode.STALK:  # it has found you: it follows, keeping its distance, circling
			if dist < STALK_DISTANCE:
				dir = Vector2(-dir.y, dir.x) * (1.0 if fmod(_t, 8.0) < 4.0 else -1.0)
			pace = speed * 0.8
		Mode.HUNT:
			pace = speed * 1.25
		Mode.FLEE:  # your light is back, or a flame is near: it pulls away
			dir = -dir
			pace = speed * 1.4
	# Candles push it back: near a flame it slows to a crawl and drifts away.
	for c in candles:
		if position.distance_to(c) < 40.0:
			pace *= 0.15
			dir += (position - (c as Vector2)).normalized() * 0.8
	if _detour_time > 0.0:
		_detour_time -= delta
		dir = (dir * 0.3 + _detour).normalized()
	var before := position
	velocity = dir.normalized() * pace
	move_and_slide()  # slides around monoliths and walls instead of passing through them
	# Stuck against something head-on: sidestep for a moment, towards the side nearer the player.
	if _detour_time <= 0.0 and pace > 5.0 and position.distance_to(before) < pace * delta * 0.25:
		var side := Vector2(-dir.y, dir.x)
		_detour = side if side.dot(to_target) >= 0.0 else -side
		_detour_time = 0.8
	if _sprite is AnimatedSprite2D:
		(_sprite as AnimatedSprite2D).flip_h = to_target.x < 0
		if (_sprite as AnimatedSprite2D).sprite_frames.has_animation("run"):
			(_sprite as AnimatedSprite2D).play("run")
	_sprite.position.y = sin(_t * 3.0) * 1.2
	_aura.energy = 0.8 + sin(_t * 5.0) * 0.1
	if dist < 10.0 and mode != Mode.FLEE:
		caught.emit()
		set_physics_process(false)


## Decide what it's doing: wander -> stalk -> hunt, and flee from bright light.
func _think(delta: float, dist: float) -> void:
	_mode_time += delta
	var near_flame := false
	for c in candles:
		if position.distance_to(c) < 40.0 or target.position.distance_to(c) < 30.0:
			near_flame = true
	var next := mode
	if near_flame or light >= 40.0:
		next = Mode.FLEE
	elif light < 12.0:
		next = Mode.HUNT
	elif mode == Mode.FLEE:
		next = Mode.WANDER
	elif mode == Mode.WANDER and (_mode_time > 5.0 or dist < 70.0):
		next = Mode.STALK
	elif mode == Mode.STALK and (_mode_time > 7.0 or light < 18.0):
		next = Mode.HUNT
	if forced_hunt:
		next = Mode.HUNT
	if next != mode:
		mode = next
		_mode_time = 0.0
		mode_changed.emit(mode)
