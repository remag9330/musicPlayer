import gc
import io
import queue
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

import bottle

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import settings

# The application opens its database on import. Never open the player's real library.
with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "DATABASE_FILE", str(Path(tmp) / "init.db")):
    from database import Database, database
    from mutex import Mutex
    from playlist import FilePlaylist
    from song_queue import SongQueue
    from webserver import setup_routes
    gc.collect()


class PlaylistTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Release SQLite connection cycles before Windows removes the temporary database.
        self.addCleanup(gc.collect)
        with patch.object(settings, "DATABASE_FILE", str(Path(tmp.name) / "test.db")):
            db = Database()
        path = patch.object(database, "db_name", db.db_name)
        path.start()
        self.addCleanup(path.stop)
        self.a, self.b, self.c = [db.add_song(name, name) for name in ("One", "Two", "Three")]
        self.player = SongQueue()
        self.app = bottle.app.push()
        self.addCleanup(bottle.app.pop)
        self.templates = str(SRC / "views")
        bottle.TEMPLATE_PATH.insert(0, self.templates)
        self.addCleanup(bottle.TEMPLATE_PATH.remove, self.templates)
        setup_routes(queue.Queue(), Mutex(self.player))

    def request(self, path, status=200, **fields):
        env = {"PATH_INFO": path, "SERVER_PROTOCOL": "HTTP/1.1"}
        setup_testing_defaults(env)
        if fields:
            body = urlencode(fields, doseq=True).encode()
            env.update(REQUEST_METHOD="POST", CONTENT_TYPE="application/x-www-form-urlencoded",
                       CONTENT_LENGTH=str(len(body)))
            env["wsgi.input"] = io.BytesIO(body)
        result = []
        content = b"".join(self.app(env, lambda code, headers, *args: result.append(code))).decode()
        self.assertEqual(int(result[0][:3]), status, content)
        return content

    def test_create_edit_and_delete(self):
        self.assertIn("New playlist", self.request("/playlists/new"))
        self.request("/playlists/new", 303, name="  晚风 & Jazz  ", song_id=[self.b, self.a])
        playlist, = database.get_all_playlists()
        self.assertEqual(playlist.name, "晚风 & Jazz")
        self.assertIn("晚风 &amp; Jazz", self.request("/playlists"))
        path = f"/playlists/{playlist.id}"
        self.assertEqual(self.request(path).count("checked"), 2)
        self.request(path, 303, name="Morning", song_id=[self.c, self.b])
        self.assertEqual(database.get_playlist(playlist.id).name, "Morning")
        self.assertEqual([s.id for s in database.get_playlist_songs(playlist.id)], [self.c, self.b])
        self.request(path + "/delete", 303, confirm="yes")
        self.assertIsNone(database.get_playlist(playlist.id))
        self.assertEqual(database.get_playlist_songs(playlist.id), [])
        self.assertEqual(database.get_total_song_count(), 3)

    def test_invalid_input_leaves_playlist_unchanged(self):
        pid = database.save_playlist("Original", [self.a])
        for name, songs in [("  ", [self.b]), ("Changed", [self.b, 999]), ("Bad", ["invalid"])]:
            self.request(f"/playlists/{pid}", 400, name=name, song_id=songs)
        self.assertEqual(database.get_playlist(pid).name, "Original")
        self.assertEqual([s.id for s in database.get_playlist_songs(pid)], [self.a])
        self.request(f"/playlists/{pid}/delete", 400, confirm="no")
        self.request("/playlists/new", 400, name="Invalid", song_id=[999])
        self.assertEqual(len(database.get_all_playlists()), 1)

    def test_built_in_and_missing_playlists_are_not_editable(self):
        for pid in (-1, -2, 999):
            path = f"/playlists/{pid}"
            self.request(path, 404)
            self.request(path, 404, name="Changed", song_id=[self.a])
            self.request(path + "/delete", 404, confirm="yes")

    def test_removing_a_playlist_preserves_shared_songs_and_ratings(self):
        user = database.add_user("Listener", "unused")
        database.add_rating(user, self.a, 5)
        first = database.save_playlist("First", [self.a, self.b])
        other = database.save_playlist("Other", [self.a, self.c, self.a])
        self.player.change_playlist(other, True, None)
        self.request(f"/playlists/{first}/delete", 303, confirm="yes")
        self.assertEqual([s.id for s in database.get_playlist_songs(other)], [self.a, self.c, self.a])
        self.assertEqual(database.get_rating_for_song(user, self.a), 5)
        self.assertEqual(self.player.playlist.id, other)
        self.assertTrue(self.player.playlist.shuffle)

    def test_wraparound_with_a_gap_in_the_stored_order(self):
        pid = database.save_playlist("With a gap", [self.a, self.b, self.c])
        database.remove_song(self.b)
        playlist = FilePlaylist(pid, "With a gap")
        self.assertEqual([playlist.get_next().id for _ in range(4)], [self.a, self.c, self.a, self.c])

    def test_one_song_and_wraparound(self):
        pid = database.save_playlist("One song", [self.b])
        playlist = FilePlaylist(pid, "One song")
        self.assertEqual([playlist.get_next().id for _ in range(3)], [self.b] * 3)

    @patch("playing_song.speaker")
    def test_edit_and_delete_active_playlist(self, audio):
        pid = database.save_playlist("Original", [self.a, self.b])
        self.player.change_playlist(pid, False, None)
        self.player.next_song()
        self.assertEqual(self.player.currently_playing.song.id, self.a)
        self.player.queue_song(self.player.currently_playing.song)
        playing = self.player.currently_playing
        self.request(f"/playlists/{pid}", 303, name="New", song_id=[self.b, self.a, self.c])
        self.assertEqual(self.player.playlist.name, "New")
        self.assertEqual(self.player.playlist.get_next().id, self.c)
        self.assertEqual(self.player.playlist.get_next().id, self.b)
        self.request(f"/playlists/{pid}/delete", 303, confirm="yes")
        self.assertIs(self.player.playlist, self.player.default_all_playlist)
        self.assertIs(self.player.currently_playing, playing)
        self.assertEqual([s.id for s in self.player.up_next], [self.a])
        audio.return_value.load.assert_called_once()

    def test_empty_playlist_is_editable_but_not_playable(self):
        pid = database.save_playlist("Draft", [self.a])
        self.player.change_playlist(pid, True, None)
        self.request(f"/playlists/{pid}", 303, name="Draft")
        self.assertIs(self.player.playlist, self.player.default_all_playlist)
        self.assertIn("Draft", self.request(f"/playlists/{pid}"))
        self.assertNotIn(pid, [p.id for p in FilePlaylist.all_available_playlists()])
