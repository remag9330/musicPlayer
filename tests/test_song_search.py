import gc
import io
import queue
import re
import sys
import tempfile
import unittest
from html import unescape
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit
from wsgiref.util import setup_testing_defaults

import bottle

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import settings

# Importing the web server opens the database. Keep it away from the user's library.
with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "DATABASE_FILE", str(Path(tmp) / "init.db")):
    from database import Database, database
    from mutex import Mutex
    from song_queue import SongQueue
    from webserver import setup_routes
    from youtube_api import SearchResult
    gc.collect()


class SongSearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(gc.collect)  # Release SQLite handles before cleanup on Windows.
        with patch.object(settings, "DATABASE_FILE", str(Path(tmp.name) / "songs.db")):
            db = Database()
        for mock in (patch.object(database, "db_name", db.db_name),
                     patch("webserver.SONGS_PER_PAGE", 2),
                     patch("webserver.Song.thumbnail_base64", return_value="")):
            mock.start()
            self.addCleanup(mock.stop)
        search = patch("webserver.search_youtube", return_value=[])
        self.search = search.start()
        self.addCleanup(search.stop)
        self.events = queue.Queue()
        self.app = bottle.app.push()
        self.addCleanup(bottle.app.pop)
        bottle.TEMPLATE_PATH.insert(0, str(SRC / "views"))
        self.addCleanup(bottle.TEMPLATE_PATH.pop, 0)
        setup_routes(self.events, Mutex(SongQueue()))

    def request(self, query="", **form):
        env = {"PATH_INFO": "/songs", "QUERY_STRING": query, "SERVER_PROTOCOL": "HTTP/1.1"}
        setup_testing_defaults(env)
        if form:
            body = urlencode(form).encode()
            env.update(PATH_INFO="/songs/play", REQUEST_METHOD="POST", CONTENT_TYPE="application/x-www-form-urlencoded",
                       CONTENT_LENGTH=str(len(body)))
            env["wsgi.input"] = io.BytesIO(body)
        headers = {}

        def start_response(status, fields, exc_info=None):
            self.assertEqual(int(status[:3]), 303 if form else 200)
            headers.update(fields)

        content = b"".join(self.app(env, start_response))
        return headers["Location"] if form else content.decode()

    def test_paging_after_merging_downloaded_and_remote_results(self):
        database.add_song("Track one", "one")
        database.add_song("Track two", "two")
        self.search.return_value = [SearchResult("one", "Duplicate", "", "", "", ""),
                                    SearchResult("three", "Remote", "", "", "", "")]
        first = self.request("search=Track&forceSearchYoutube=true")
        self.assertIn("Page 1 / 2", first)
        self.assertNotIn("Remote", first)
        link = re.search(r'href="([^"]+)">Next</a>', first)
        self.assertIsNotNone(link)
        second = self.request(urlsplit(unescape(link.group(1))).query)
        self.assertIn("Page 2 / 2", second)
        self.assertIn("Remote", second)
        self.assertEqual(second.count("<li>"), 1)

    def test_remote_only_and_empty_results(self):
        self.search.return_value = [SearchResult("only", "Remote", "", "", "", "")]
        result = self.request("search=missing")
        self.assertIn("Remote", result)
        self.assertIn("Page 1 / 1", result)
        self.search.return_value = []
        self.assertIn("Page 1 / 1", self.request("search=missing"))

    def test_out_of_range_page_shows_the_last_slice(self):
        for name in ("One", "Two", "Three"):
            database.add_song(name, name)
        result = self.request("page=99")
        self.assertIn("Page 2 / 2", result)
        self.assertIn("Three", result)
        self.search.assert_not_called()

    def test_local_search_stays_local_on_the_first_page(self):
        song_id = database.add_song("Local", "one")
        result = self.request("search=Local&page=-1")
        self.assertIn("Page 1 / 1", result)
        self.assertNotIn('name="forceSearchYoutube"', result)
        redirect = urlsplit(self.request(id=song_id, search="Local", page="1"))
        self.assertEqual(parse_qs(redirect.query), {"search": ["Local"], "page": ["1"]})
        self.search.assert_not_called()

    def test_search_survives_queueing_a_song(self):
        term = "晚风 & C++ #1"
        database.add_song(term + " A", "one")
        database.add_song(term + " B", "two")
        song_id = database.add_song(term + " C", "three")
        params = dict(search=term, page="2", forceSearchYoutube="true")
        page = self.request(urlencode(params))
        self.search.assert_called_once_with(term, "video")
        self.assertIn('name="forceSearchYoutube" value="true"', page)
        redirect = urlsplit(self.request(id=song_id, **params))
        self.assertEqual(self.events.get_nowait().song_id, song_id)
        self.assertEqual(redirect.path, "/songs")
        self.assertEqual(parse_qs(redirect.query), {k: [v] for k, v in params.items()})
