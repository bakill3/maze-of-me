import zipfile

from tools.install_art import install


def test_install_extracts_frames_only_and_safely(tmp_path):
    z = tmp_path / "pack.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("0x72_DungeonTilesetII_v1.7/frames/knight_m_idle_anim_f0.png", b"png")
        f.writestr("0x72_DungeonTilesetII_v1.7/frames/floor_1.png", b"png")
        f.writestr("0x72_DungeonTilesetII_v1.7/0x72_DungeonTilesetII_v1.7.png", b"sheet")
        f.writestr("0x72_DungeonTilesetII_v1.7/tile_list_v1.7", b"list")
        f.writestr("__MACOSX/frames/._floor_1.png", b"junk")
    dest = tmp_path / "dungeon"
    assert install(z, dest) == 2
    assert sorted(p.name for p in (dest / "frames").iterdir()) == ["floor_1.png", "knight_m_idle_anim_f0.png"]
    assert (dest / "CREDITS.txt").exists()
