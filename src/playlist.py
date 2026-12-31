from typing import Callable, Optional

from song import DownloadState, NullSong, Song
from database import database

# Songs must be rated at least this to be picked by HighRatedSongsPlaylist
MIN_HIGH_RATING = 4

class Playlist:
    def __init__(self, id: int, name: str) -> None:
        self.id = id
        self.name = name
        self.shuffle = False

    def get_next(self) -> Song:
        raise NotImplementedError()

class AllAvailableCachedSongsPlaylist(Playlist):
    playlist_name = "All Downloaded Songs"
    playlist_id = -1

    def __init__(self) -> None:
        super().__init__(self.playlist_id, self.playlist_name)
        self.whos_listening: Callable[[], list[int]] = lambda: []

    def get_next(self) -> Song:
        whos_listening = self.whos_listening()
        song = database.get_random_song_rated_not_low_by_users(whos_listening)
        return Song.from_db_song(song, DownloadState.Downloaded) if song else NullSong()

class HighRatedSongsPlaylist(Playlist):
    playlist_name = "My Top Rated Songs"
    playlist_id = -2

    def __init__(self) -> None:
        super().__init__(self.playlist_id, self.playlist_name)
        self.user_id: Optional[int] = None
        self.min_rating: int = MIN_HIGH_RATING

    def get_next(self) -> Song:
        if self.user_id is None:
            return NullSong()

        song = database.get_random_high_rated_song_by(self.user_id, self.min_rating)

        if song is None:
            return NullSong()

        return Song.from_db_song(song, DownloadState.Downloaded)

class FilePlaylist(Playlist):
    def __init__(self, id: int, name: str) -> None:
        super().__init__(id, name)
        self.current_song_idx: int = -1 # Start just before first, `get_next()` will "prime" to the first item
        self.current_song_id: Optional[int] = None

    def get_next(self) -> Song:
        if self.shuffle:
            song = database.get_random_playlist_song(self.id)
        else:
            song, self.current_song_idx = database.get_next_playlist_song(self.id, self.current_song_idx)
            self.current_song_id = song.id if song else None
        return Song.from_db_song(song, DownloadState.Downloaded) if song else NullSong()

    def refresh(self, name: str, song_ids: "list[int]") -> None:
        self.name = name
        # Keep the playlist position even if a manually queued song is playing.
        if self.current_song_id is None or self.current_song_id not in song_ids:
            self.current_song_idx = -1
            self.current_song_id = None
        elif self.current_song_idx >= len(song_ids) or song_ids[self.current_song_idx] != self.current_song_id:
            self.current_song_idx = song_ids.index(self.current_song_id)

    def add_song(self, song: Song) -> None:
        database.add_song_to_playlist(song.id, self.id)

    @staticmethod
    def create_playlist(name: str, songs: "list[Song]") -> Playlist:
        id = database.save_playlist(name, [song.id for song in songs])
        return FilePlaylist(id, name)

    @staticmethod
    def all_available_playlists() -> "list[Playlist]":
        playlists: list[Playlist] = [AllAvailableCachedSongsPlaylist(), HighRatedSongsPlaylist()]
        playlists += [FilePlaylist(p.id, p.name) for p in database.get_all_playlists(include_empty=False)]
        return playlists
