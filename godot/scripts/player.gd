class_name Player
extends CharacterBody2D
## You. Walks with WASD / arrows and carries a lantern into the dark.

const SPEED := 86.0
const ACCEL := 900.0

var frozen := false
var _body: Node2D
var _light: PointLight2D
var _t := 0.0
var _strength := 1.0


func _init() -> void:
	var shadow := Sprite2D.new()
	shadow.texture = Tiles.shadow()
	shadow.position = Vector2(0, 1)
	shadow.z_index = -1
	add_child(shadow)
	_body = Art.character("player")
	add_child(_body)

	var shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(8, 6)
	shape.shape = rect
	shape.position = Vector2(0, -2)
	add_child(shape)

	_light = Tiles.light(Color(1.0, 0.9, 0.75), 0.95, 1.0)
	_light.position = Vector2(0, -8)
	_light.shadow_enabled = Prefs.quality() >= 1  # the lantern casts real shadows behind things
	_light.shadow_filter = Light2D.SHADOW_FILTER_PCF5
	_light.shadow_color = Color(0, 0, 0, 0.85)
	_light.range_item_cull_mask = 1 | 2  # also reveals writing that only lantern light can show
	add_child(_light)
	motion_mode = CharacterBody2D.MOTION_MODE_FLOATING


## 0..1: how much lantern is left. The pool of light shrinks and dims with it.
func set_light_strength(v: float) -> void:
	_strength = clampf(v, 0.0, 1.0)


func _physics_process(delta: float) -> void:
	var dir := Vector2.ZERO
	if not frozen:
		dir = Input.get_vector("move_left", "move_right", "move_up", "move_down")
	velocity = velocity.move_toward(dir * SPEED, ACCEL * delta)
	move_and_slide()

	_t += delta
	var moving := velocity.length() > 5.0
	if _body is AnimatedSprite2D:
		var a := _body as AnimatedSprite2D
		a.play("run" if moving else "idle")
		if absf(velocity.x) > 1.0:
			a.flip_h = velocity.x < 0
	else:
		# 1-bit fallback: a little hop instead of a walk cycle
		if moving:
			_body.position.y = -absf(sin(_t * 11.0)) * 1.5
			if absf(velocity.x) > 1.0:
				(_body as Sprite2D).flip_h = velocity.x < 0
		else:
			_body.position.y = lerpf(_body.position.y, 0.0, 10.0 * delta)

	# the lantern breathes, and shrinks as it burns down
	var flicker := sin(_t * 2.3) * 0.05 + (sin(_t * 17.0) * 0.04 if _strength < 0.3 else 0.0)
	_light.texture_scale = lerpf(0.45, 1.0, _strength)
	_light.energy = lerpf(0.7, 1.0, _strength) + flicker
