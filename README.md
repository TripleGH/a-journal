# Come to the Fire slides

Picture slides made from Aletha Hinthorn's daily devotional, "Aletha Hinthorn's Journal."

This folder is a public shelf. A scheduling tool picks the pictures up from here and posts them to Instagram @cometothefire.

How it is laid out:

- One folder per post, named by the post date (year-month-day).
- `feed` holds the slides for the Instagram carousel. From November 18, 2026 they are 1080 x 1350 (Instagram's 4:5 portrait size). Older folders hold square 1080 x 1080 slides.
- `story` holds the tall pictures for the stories (1080 x 1920), one for every slide: `story-01.jpg`, `story-02.jpg` and so on.
- A `posted.json` file inside a date folder means that post has already gone out.
- `looks.json` is the picture log: which kind of picture each post used, so no two posts look alike.
- `weekend` holds the Saturday and Sunday posts and their own picture log. See `weekend/README.md`.

The words on the slides come from Aletha's post.

## The look

From December 5, 2026 the weekday posts wear the garden look that the weekend posts already had: soft painted flowers and calligraphy-like letters. Gregg that day: Mom "much prefers" it, so "do all of them like that." The first weekday post in this look is the one for Monday, December 7, 2026.

From December 24, 2026 the flowers stay and the letters change. Gregg asked for a simpler serif, set flush left, with a big first letter: the words are now upright Lora, and each slide opens with one large calligraphy letter in a flower color. The words changed too: every set opens with a hook from Aletha's post, builds to one moment, turns to the reader, and ends by asking her to send it to someone. From December 26, 2026 the weekend posts follow the same look and the same writing rules, and come from the same maker. This is the standard for every post.

Before that (November 17 to December 4, 2026) the weekday slides were dark painted skies with white letters. That maker is in this shelf's history: `tools/scenes.py` and `tools/make_slides.py` as of commit 45cb660.

## The slide maker

Run it as `python3 tools/make_slides.py slides.json out`. For a Saturday or Sunday post add `--weekend`, which changes only the picture log it writes to. Run `python3 tools/make_slides.py --list` for the names of the picture types and colour stories.

- `tools/make_slides.py` sets the words and checks every slide. It stops with a plain message instead of making a bad slide.
- `tools/garden.py` paints the pictures with code: roses, peonies, hydrangeas, blossom branches, garlands, garden lattice, soft stripes and fine gold lines. No photos and no AI image tool, so a picture can never contain a person.
- `tools/fonts` holds the typefaces, both with an open licence: Lora for the words, and EB Garamond Italic for the big first letter and the verse references.
- `tools/render_slides.py` is the old name. It calls the maker.

It needs Python with numpy, opencv, Pillow, and Playwright with Chromium.

The rules it enforces:

1. Every slide gets its own picture. No picture type and no colour story twice in one post. No post repeats another post, weekday or weekend.
2. No people in any picture.
3. The words are the same size on every slide of a post.
4. The words stay inside a safe box with room on every side, the most at the bottom.
5. No flower, leaf or line sits behind a word. Strong contrast behind every word, measured on the finished slide.
6. Light pictures only. The two dark colour stories are used only when picked by hand.
7. Every slide also gets its own tall story picture, painted and checked the same way.
