%title = "Edit playlist" if playlist else "New playlist"
<!DOCTYPE html>
<html lang="en">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>{{title}} - Home Music Player</title>
        <link href="/static/styles.css" rel="stylesheet">
        <script defer src="/static/playlist.js"></script>
    </head>
    <body>
        <h1>{{title}}</h1>
        <a href="/playlists" class="centre top_spacing">Back to Playlists</a>
        <form method="post" class="simple_form" id="playlist-editor">
            <label>Playlist name
                <input name="name" required value="{{playlist.name if playlist else ''}}">
            </label>
            <button type="submit">Save playlist</button>
            <p>Check songs to add them. Unchecking a song only removes it from this playlist.</p>
            %for heading, songs, checked in [("In this playlist", selected, True), ("Downloaded songs", available, False)]:
                <h2>{{heading}}</h2>
                %if not checked:
                    <input hidden type="search" id="song-filter" aria-label="Filter downloaded songs" placeholder="Filter downloaded songs">
                %end
                <ul id="{{'selected' if checked else 'available'}}">
                    %for song in songs:
                        <li>
                            <label>
                                <input type="checkbox" name="song_id" value="{{song.id}}" {{'checked' if checked else ''}}>
                                {{song.name}}
                            </label>
                        </li>
                    %end
                </ul>
            %end
        </form>
        %if playlist:
            <details>
                <summary>Delete playlist</summary>
                <form method="post" action="/playlists/{{playlist.id}}/delete">
                    <p>Delete “{{playlist.name}}”? Your downloaded songs will be kept.</p>
                    <button type="submit" name="confirm" value="yes">Confirm deletion</button>
                </form>
            </details>
        %end
    </body>
</html>
