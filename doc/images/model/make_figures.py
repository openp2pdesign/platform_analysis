"""
Draw the figures of how platform_analysis rebuilds interactions, one for each
platform, in the style of the 2017 article (commits.svg and issues.svg).

Run: python make_figures.py [output folder]     (no packages needed)
The font file IBMPlexSans-Regular-Latin1.woff2 must be in the same folder.
To add a platform, add a figure at the end. In a figure, each row is one event
of the platform; each link goes from who acts to whom is reached.
"""
import base64
import sys
from pathlib import Path

# Colours of the 2017 figures
GREEN, BLUE, PINK = "#44aa00", "#37abc8", "#ff8080"
JOINED, MENTION = "#ffc761", "#e3842c"
GREY, BRACE, BLACK = "#999999", "#eeeeee", "#000000"
# New ones: replies, and links that non-humans start or cause
REPLY, OTHER = "#8b63b5", "#5f6b76"

# The font is inside each figure, so that it looks the same everywhere. It is
# the original file of IBM, under the SIL Open Font License
FONT = "'IBM Plex Sans', sans-serif"
FONT_FILE = Path(__file__).with_name("IBMPlexSans-Regular-Latin1.woff2")
SIZE, LINE = 20, 24
X_TEXT, X_BRACE, X_NAME = 20, 262, 296
PEOPLE = {"Alice": GREEN, "Bob": PINK, "Carol": BLUE}

# Width of the characters of IBM Plex Sans, in thousandths of the font size
W = dict(zip(" .,:;'()@-", [
    236, 272, 272, 292, 292, 242, 335, 335, 891, 399]))
W.update(dict(zip("abcdefghijklmnopqrstuvwxyz", [
    534, 580, 503, 580, 549, 324, 528, 568, 250, 250, 527, 272, 873, 568,
    560, 580, 580, 367, 487, 351, 568, 492, 768, 507, 499, 464])))
W.update(dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", [
    641, 653, 621, 671, 583, 559, 695, 707, 400, 510, 634, 501, 812, 707,
    708, 606, 708, 640, 581, 572, 678, 609, 891, 613, 593, 580])))


def width(text, size=SIZE):
    return sum(W.get(c, 600) for c in text) * size / 1000


def text(x, y, words, colour=BLACK, size=SIZE):
    # The width is written too: without IBM Plex, another font fits in the same
    # space. Spaces at the end do not count
    wide = width(words.rstrip(), size)
    words = words.replace("&", "&amp;").replace("<", "&lt;")
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" '
            f'textLength="{wide:.1f}" lengthAdjust="spacingAndGlyphs" '
            f'fill="{colour}">{words.rstrip()}</text>')


def arrow(path, tip, direction, colour):
    x, y = tip
    dx, dy = {"left": (1, 0), "right": (-1, 0), "up": (0, 1)}[direction]
    a = f"{x + dx * 9 + dy * 4.6:.1f},{y + dy * 9 + dx * 4.6:.1f}"
    b = f"{x + dx * 9 - dy * 4.6:.1f},{y + dy * 9 - dx * 4.6:.1f}"
    return (f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="2"/>'
            f'<path d="M{x:.1f},{y:.1f} L{a} L{b} z" fill="{colour}"/>')


def plain(path, colour):
    return f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="2"/>'


def figure(name, title, rows, links, legend, directed=True):
    """
    rows:   (title, [lines], actor, human). A line is a list of (words, colour).
    links:  (from row, to row, colour, letter), drawn on the right.
            (row, "word", colour, letter), from the actor to a word in the row.
    legend: (letter or None, colour, meaning)
    directed: False for lines without arrowheads, between two people.
    """
    out, y = [], 34
    inside = {}
    for link in links:
        if isinstance(link[1], str):
            inside.setdefault(link[0], []).append(link)

    # Where each row starts, and where the name of its actor is
    place = []
    for i, (head, lines, actor, human) in enumerate(rows):
        height = max(1, len(lines)) * LINE
        middle = y + 8 + height / 2 + 6
        place.append((y, height, middle))
        y += height + (92 if i in inside else 52)

    # Links on the right: one lane for each, longer links further out
    right = [k for k in links if not isinstance(k[1], str)]
    right.sort(key=lambda k: (abs(k[0] - k[1]), k[0]))
    ports = {}
    for n, (a, b, colour, letter) in enumerate(right):
        ports.setdefault(a, []).append((b, n))
        ports.setdefault(b, []).append((a, n))
    port_y = {}
    for row, ends in ports.items():
        up = sorted((e for e in ends if e[0] < row),
                    key=lambda e: (row - e[0], e[1]))
        down = sorted((e for e in ends if e[0] > row),
                      key=lambda e: (-(e[0] - row), -e[1]))
        order = up + down
        for p, (_, n) in enumerate(order):
            port_y[row, n] = (place[row][2] - 6 +
                              (p - (len(order) - 1) / 2) * 11)
    # Each link starts and ends beside the name, and bends after the longest one
    beside = [X_NAME + width(r[2]) + (0 if r[3] else 14) + 10 for r in rows]
    start = max(beside) + 2
    lanes, furthest = [], start
    for n, (a, b, colour, letter) in enumerate(right):
        lane = 0
        while any(m == lane and min(a, b) < d and c < max(a, b)
                  for m, c, d in lanes):
            lane += 1
        lanes.append((lane, min(a, b), max(a, b)))
        y1, y2 = port_y[a, n], port_y[b, n]
        reach = 44 + lane * 52
        bend = reach / 0.75
        path = (f"M{beside[a]:.1f},{y1:.1f} H{start + 10:.1f} "
                f"c{bend:.1f},0 {bend:.1f},{y2 - y1:.1f} 0,{y2 - y1:.1f} "
                f"H{beside[b] + 4:.1f}")
        if directed:
            out.append(arrow(path, (beside[b], y2), "left", colour))
        else:
            out.append(plain(path.rsplit(" ", 1)[0] + f" H{beside[b]:.1f}",
                             colour))
        if letter:
            # Beside the curve, a little lower in the outer lanes
            out.append(text(start + 10 + reach + 5, (y1 + y2) / 2 + 5,
                            f"({letter})", size=16))
        furthest = max(furthest, start + 10 + reach + 30)

    # Rows
    for i, (head, lines, actor, human) in enumerate(rows):
        top, height, middle = place[i]
        out.append(text(X_TEXT, top, head))
        words_at = {}
        for l, line in enumerate(lines):
            x = X_TEXT
            for words, colour in line:
                out.append(text(x, top + (l + 1) * LINE, words, colour))
                words_at[words.strip()] = (x + width(words) / 2,
                                           top + (l + 1) * LINE)
                x += width(words)
        # Brace, as a curve so that it looks the same with any font
        b, m, c = top + 13 + height, middle - 6, X_BRACE
        t = min(top + 9, 2 * m - b, b - 44)
        b = max(b, 2 * m - t)
        out.append(
            f'<path d="M{c},{t} q9,0 9,9 V{m - 8:.1f} q0,8 8,8 q-8,0 -8,8 '
            f'V{b - 9:.1f} q0,9 -9,9" fill="none" stroke="{BRACE}" '
            f'stroke-width="5"/>')
        # Name: people as text, non-humans in a frame
        if human:
            out.append(text(X_NAME, middle, actor, PEOPLE[actor]))
        else:
            out.append(f'<rect x="{X_NAME}" y="{middle - 20:.1f}" '
                       f'width="{width(actor) + 14:.1f}" height="28" '
                       f'fill="none" stroke="{BLACK}" stroke-width="1.5"/>')
            out.append(text(X_NAME + 7, middle, actor))
        # Links to a word in the same row
        for _, word, colour, letter in inside.get(i, []):
            wx, wy = words_at[word]
            nx, ny = X_NAME + width(actor) / 2, middle + 8
            low = top + height + 52
            path = (f"M{nx:.1f},{ny:.1f} V{low - 30:.1f} "
                    f"C{nx:.1f},{low + 2:.1f} {wx:.1f},{low + 2:.1f} "
                    f"{wx:.1f},{low - 30:.1f} V{wy + 14:.1f}")
            out.append(arrow(path, (wx, wy + 7), "up", colour))
            out.append(text((wx + nx) / 2 - 9, low + 10, f"({letter})",
                            size=16))

    # Legend
    y += 2
    for letter, colour, meaning in legend:
        if colour == "frame":
            out.append(f'<rect x="{X_TEXT}" y="{y - 13}" width="26" '
                       f'height="16" fill="none" stroke="{BLACK}" '
                       f'stroke-width="1.5"/>')
        else:
            if directed:
                out.append(arrow(f"M{X_TEXT},{y - 5} h20",
                                 (X_TEXT + 28, y - 5), "right", colour))
            else:
                out.append(plain(f"M{X_TEXT},{y - 5} h28", colour))
        words = f"({letter}) {meaning}" if letter else meaning
        out.append(text(X_TEXT + 38, y, words, size=16))
        furthest = max(furthest, X_TEXT + 38 + width(words, 16) + 20)
        y += 23
    w, h = round(furthest + 10), round(y)
    font = base64.b64encode(FONT_FILE.read_bytes()).decode()
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
           f'width="{w}" height="{h}" font-family="{FONT}" role="img">'
           f'<title>{title}</title>'
           f"<style>@font-face{{font-family:'IBM Plex Sans';"
           f"src:url(data:font/woff2;base64,{font}) format('woff2')}}</style>"
           f'<rect width="{w}" height="{h}" fill="#ffffff"/>\n'
           + "\n".join(out) + "\n</svg>\n")
    (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")


def grey(*lines):
    return [[(line, GREY)] for line in lines]


OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
OUT.mkdir(parents=True, exist_ok=True)
NON_HUMAN = (None, "frame", "acts, and is not a person")

# --- Version control: the same model, each with its own words
for name, title, change in (("git", "Git", "Commit"),
                            ("mercurial", "Mercurial", "Changeset"),
                            ("subversion", "Subversion", "Revision")):
    a, b, c = (("File A", GREEN), ("File B", BLUE), ("File C", PINK))
    figure(
        name, f"Interactions in {title}: changing the same file",
        [(f"{change} 01", [[a], [b]], "Alice", True),
         (f"{change} 02", [[b], [c]], "Bob", True),
         (f"{change} 03", [[a], [c]], "Carol", True)],
        [(1, 0, BLUE, None), (2, 1, PINK, None), (2, 0, GREEN, None)],
        [(None, GREEN, "changed File A after"),
         (None, BLUE, "changed File B after"),
         (None, PINK, "changed File C after")])

# --- GitHub
figure(
    "github-issues", "Interactions in GitHub issues",
    [("Issue 01", grey("Lorem ipsum dolor", "sit amet, consectetur") +
      [[("adipiscing ", GREY), ("@Bob", PINK)]], "Alice", True),
     ("Comment 01", grey("Lorem ipsum dolor") +
      [[("sit amet ", GREY), ("@Carol", BLUE)]], "Bob", True),
     ("Comment 02", grey("Lorem ipsum dolor") +
      [[("elit ", GREY), ("@Alice", GREEN)]], "Carol", True)],
    [(1, 0, JOINED, "a"), (2, 1, JOINED, "a"), (2, 0, JOINED, "a"),
     (0, "@Bob", MENTION, "b"), (1, "@Carol", MENTION, "b"),
     (2, "@Alice", MENTION, "b")],
    [("a", JOINED, "joined the discussion after"), ("b", MENTION, "mentioned")])

figure(
    "github-pull-requests", "Interactions in GitHub pull requests",
    [("Repository", grey("Owner"), "Alice", True),
     ("Fork", grey("Copy of the repository"), "Bob", True),
     ("Pull request 01", grey("Lorem ipsum dolor"), "Bob", True),
     ("Merge", grey("Pull request 01"), "Carol", True),
     ("Pull request 02", grey("Update a package"),
      "GitHub Actor (package update)", False),
     ("Check", grey("Failed on pull request 02"), "GitHub Actor (pull request)", False)],
    [(1, 0, JOINED, "a"), (2, 0, MENTION, "b"), (3, 2, REPLY, "c"),
     (4, 0, MENTION, "b"), (5, 4, OTHER, "d")],
    [("a", JOINED, "forked the repository of"),
     ("b", MENTION, "opened a pull request to"),
     ("c", REPLY, "merged the pull request of"),
     ("d", OTHER, "reported a failed check on the pull request of"), NON_HUMAN])

# --- Discussions with replies: two networks.
# "Answered": who turns to whom, with direction. "Took part together": who
# was in the same discussion, without direction.
post = [("Post 01", grey("Lorem ipsum dolor", "sit amet, consectetur"),
         "Alice", True),
        ("Post 02", grey("Reply to post 01", "Lorem ipsum dolor"),
         "Bob", True),
        ("Post 03", grey("Lorem ipsum dolor") +
         [[("sit amet ", GREY), ("@Bob", PINK)]], "Carol", True)]
email = [("Email 01", grey("Subject: Lorem ipsum", "To: the list"),
          "Alice", True),
         ("Email 02", grey("Re: Lorem ipsum", "In reply to email 01"),
          "Bob", True),
         ("Email 03", grey("Re: Lorem ipsum", "In reply to email 02") +
          [[("Cc: ", GREY), ("Alice", GREEN)]], "Carol", True)]
together = [(1, 0, JOINED, None), (2, 1, JOINED, None), (2, 0, JOINED, None)]
same_discussion = (None, JOINED, "took part in the same discussion")

figure("discourse-answered", "Answered, in a Discourse topic", post,
       [(1, 0, REPLY, "a"), (2, "@Bob", MENTION, "b")],
       [("a", REPLY, "replied to"), ("b", MENTION, "mentioned")])
figure("discourse-took-part", "Took part together, in a Discourse topic",
       post, together, [same_discussion], directed=False)
figure("mailman-answered", "Answered, in a Mailman mailing list", email,
       [(1, 0, REPLY, "a"), (2, 1, REPLY, "a"), (2, "Alice", MENTION, "b")],
       [("a", REPLY, "replied to"), ("b", MENTION, "wrote directly to")])
figure("mailman-took-part", "Took part together, in a Mailman mailing list",
       email, together, [same_discussion], directed=False)

# --- Followers
figure(
    "twitter", "Connections in Twitter",
    [("Account 01", grey("Follows 02"), "Alice", True),
     ("Account 02", grey("Follows 01 and 03"), "Bob", True),
     ("Account 03", grey("Follows 01"), "Carol", True)],
    [(0, 1, GREEN, None), (1, 0, PINK, None), (1, 2, PINK, None),
     (2, 0, BLUE, None)],
    [(None, GREY, "follows (in the colour of who follows)")])

# --- OpenMetaDesign: the same two networks. Changes are in both
WITH_IT = "#A8327D"
rows = [("Activity 01", grey("Created"), "Alice", True),
        ("Activity 01", grey("Edited"), "Carol", True),
        ("Message 01", grey("About activity 01") +
         [[("Lorem ipsum ", GREY), ("@Bob", PINK)]], "Alice", True),
        ("Message 02", grey("Reply to message 01"), "Bob", True),
        ("Message 03", grey("Lorem ipsum dolor"), "Carol", True),
        ("Flow 01", grey("Created, to activity 02"), "Carol", True),
        ("Activity 02", grey("Deleted"), "Bob", True),
        ("Flow 01", grey("Deleted with activity 02"),
         "OpenMetaDesign Actor (activity deleted)", False)]
figure("openmetadesign-answered", "Answered, in OpenMetaDesign", rows,
       [(1, 0, BLUE, "c"), (2, "@Bob", MENTION, "b"), (3, 2, REPLY, "a"),
        (7, 5, BLUE, "c"), (7, 6, OTHER, "d"), (6, 5, WITH_IT, "e")],
       [("a", REPLY, "replied to"), ("b", MENTION, "mentioned"),
        ("c", BLUE, "changed the same item after"),
        ("d", OTHER, "acted because of"),
        ("e", WITH_IT, "deleted, and an item of this person with it"),
        NON_HUMAN])
figure("openmetadesign-took-part", "Took part together, in OpenMetaDesign",
       rows,
       [(1, 0, BLUE, "b"), (3, 2, JOINED, "a"), (4, 3, JOINED, "a"),
        (4, 2, JOINED, "a"), (7, 5, BLUE, "b"), (7, 6, OTHER, "c"),
        (6, 5, WITH_IT, "d")],
       [("a", JOINED, "took part in the same discussion"),
        ("b", BLUE, "changed the same item"),
        ("c", OTHER, "acted because of"),
        ("d", WITH_IT, "deleted, and an item of the other person with it"),
        NON_HUMAN], directed=False)
