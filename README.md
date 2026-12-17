## your watch-history.json can be requested [here](https://takeout.google.com)
![export guide](img/export.png)
## you can get a youtube data api v3 key [here](https://developers.google.com/youtube/data/getting-started)
* requires [uv](https://docs.astral.sh/uv/#installation) to be installed

to use, simply edit the .env file with your api key, drop your `watch-history.json` in this folder, and run ```uv run --env-file .env youtube-watchtime```
