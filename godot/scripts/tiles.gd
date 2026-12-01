class_name Tiles
extends RefCounted
## Art helpers: sprites from the Kenney 1-bit sheet, light textures, mood palettes.

const SIZE := 16

# Sheet coordinates (column, row) of the tiles we use.
const PLAYER := Vector2i(25, 0)
const CHARACTER_SPRITES := {
	"child": Vector2i(29, 4),
	"archivist": Vector2i(24, 2),
	"shadow": Vector2i(24, 8),
}
const CHARACTER_COLORS := {
	"child": Color(1.0, 0.85, 0.45),
	"archivist": Color(0.5, 0.95, 0.85),
	"shadow": Color(0.7, 0.45, 1.0),
}
const MEMORY_SPRITES := [Vector2i(33, 15), Vector2i(41, 10), Vector2i(32, 15)]
const WALL := Vector2i(10, 17)
const FLOORS := [Vector2i(1, 0), Vector2i(2, 0), Vector2i(0, 0), Vector2i(0, 0), Vector2i(0, 0)]
const DOOR_LOCK := Vector2i(0, 11)
const ALTAR := Vector2i(39, 10)
const CANDLES := [Vector2i(3, 15), Vector2i(4, 15), Vector2i(5, 15)]
const PROPS := {
	"happy": [Vector2i(5, 6), Vector2i(2, 7), Vector2i(6, 8), Vector2i(0, 1), Vector2i(4, 1)],
	"sad": [Vector2i(5, 6), Vector2i(17, 7), Vector2i(0, 14), Vector2i(2, 15), Vector2i(6, 8)],
	"angry": [Vector2i(0, 15), Vector2i(2, 15), Vector2i(0, 14), Vector2i(2, 7), Vector2i(0, 3)],
	"neutral": [Vector2i(5, 6), Vector2i(2, 7), Vector2i(21, 0), Vector2i(17, 7), Vector2i(0, 3)],
}

# wall tint, floor tint, ambient darkness, particle/fog colour
const PALETTES := {
	"happy": [Color(0.95, 0.72, 0.4), Color(0.55, 0.42, 0.25), Color(0.30, 0.25, 0.22), Color(1.0, 0.85, 0.55)],
	"sad": [Color(0.42, 0.58, 0.85), Color(0.22, 0.3, 0.45), Color(0.13, 0.16, 0.24), Color(0.6, 0.75, 1.0)],
	"angry": [Color(0.9, 0.3, 0.25), Color(0.45, 0.14, 0.12), Color(0.24, 0.10, 0.10), Color(1.0, 0.45, 0.3)],
	"neutral": [Color(0.7, 0.7, 0.68), Color(0.32, 0.32, 0.33), Color(0.17, 0.17, 0.19), Color(0.85, 0.85, 0.9)],
	"heart": [Color(0.95, 0.9, 1.0), Color(0.45, 0.4, 0.55), Color(0.20, 0.18, 0.26), Color(1.0, 0.95, 1.0)],
}

static var _texture: Texture2D
static var _light: GradientTexture2D
static var _dot: ImageTexture
static var _shadow: ImageTexture


static func texture() -> Texture2D:
	if _texture == null:
		_texture = load("res://assets/tiles.png")
	return _texture


static func atlas(cell: Vector2i) -> AtlasTexture:
	var a := AtlasTexture.new()
	a.atlas = texture()
	a.region = Rect2(cell.x * SIZE, cell.y * SIZE, SIZE, SIZE)
	return a


static func sprite(cell: Vector2i, color: Color = Color.WHITE) -> Sprite2D:
	var s := Sprite2D.new()
	s.texture = atlas(cell)
	s.modulate = color
	return s


static func palette(mood: String) -> Array:
	return PALETTES.get(mood, PALETTES["neutral"])


## Soft round light texture used by every PointLight2D.
static func light_texture() -> GradientTexture2D:
	if _light == null:
		var g := Gradient.new()
		g.set_color(0, Color(1, 1, 1, 1))
		g.set_color(1, Color(1, 1, 1, 0))
		g.add_point(0.35, Color(1, 1, 1, 0.55))
		_light = GradientTexture2D.new()
		_light.gradient = g
		_light.fill = GradientTexture2D.FILL_RADIAL
		_light.fill_from = Vector2(0.5, 0.5)
		_light.fill_to = Vector2(1.0, 0.5)
		_light.width = 256
		_light.height = 256
	return _light


static func light(color: Color, scale: float, energy: float = 1.0) -> PointLight2D:
	var l := PointLight2D.new()
	l.texture = light_texture()
	l.color = color
	l.texture_scale = scale
	l.energy = energy
	return l


## A soft dark ellipse to ground characters on the floor.
static func shadow() -> ImageTexture:
	if _shadow == null:
		var img := Image.create(14, 6, false, Image.FORMAT_RGBA8)
		for y in 6:
			for x in 14:
				var d := Vector2((x - 6.5) / 7.0, (y - 2.5) / 3.0).length()
				img.set_pixel(x, y, Color(0, 0, 0, clampf(1.0 - d, 0.0, 1.0) * 0.55))
		_shadow = ImageTexture.create_from_image(img)
	return _shadow


## A tiny white square for particles.
static func dot() -> ImageTexture:
	if _dot == null:
		var img := Image.create(2, 2, false, Image.FORMAT_RGBA8)
		img.fill(Color.WHITE)
		_dot = ImageTexture.create_from_image(img)
	return _dot
