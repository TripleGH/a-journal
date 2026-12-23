# weekend

Pictures for Mom's Saturday and Sunday posts (older Come to the Fire devotionals).

From December 26, 2026 the weekend posts are the same as the weekday posts, in look and in writing. Gregg, December 23, 2026: "make the weekend posts the same in both look at content. this is the new standard."

- `<run date>/feed/slide-NN.jpg` and `<run date>/story/story-NN.jpg`: one folder per post, named for the day it runs, with a feed picture and a story picture for every slide. (Folders before December 26, 2026 hold the older look, and call the first story picture `story-single.jpg`.)
- `looks.json`: the log of which pictures the weekend posts used, so no two posts look alike.
- `tools/make_slides.py`: only passes the call along. The one slide maker is `tools/make_slides.py` at the top of the repo.

To make a weekend post: `python3 tools/make_slides.py slides.json out --weekend`

The old weekend maker is in this shelf's history, as of commit 7f1638a.
