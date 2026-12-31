<!DOCTYPE html>
<html lang="en">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>Playlists - Home Music Player</title>
        <link href="/static/styles.css" rel="stylesheet">
    </head>
    <body>
        <h1>Playlists</h1>
        <a href="/" class="centre top_spacing bottom_spacing">Back to Queue</a>
        <a href="/playlists/new" class="centre">Create a playlist</a>
        <h2>Saved playlists</h2>
        %if not playlists:
            <p class="centre">No saved playlists yet.</p>
        %end
        %for playlist in playlists:
            <a class="playlist-link" href="/playlists/{{playlist.id}}">{{playlist.name}}</a>
        %end
        <p>Choose a playlist to edit it. Playlists with songs are available in the player.</p>
    </body>
</html>
