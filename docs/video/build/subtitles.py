# Subtitle cues from word timings. A cue never crosses a sentence boundary; long
# sentences split at commas, or before words such as "and" or "so"; a cue has at most
# two lines of 42 characters, and no line or cue ends on a word that belongs with the
# next one ("the", "of", "to" …).
import re

MAX_LINE, MAX_CUE_SECS, MIN_CUE_SECS = 42, 7.0, 1.0
# a line or cue shouldn't end on these: they belong with the words after them
CLINGY = set("""a an the of to in on into onto for with without by from at about over under than as per
its their his her our your my this that these those each every no any some all more most less such
is are was were be been being can could may might will would should must has have had do does did not
very how what which who whose where when why one two three four five six seven eight nine ten
and but or nor so because if unless whether while until though although since
i you he she we they point""".split())
# spoken numbers, shown as figures in subtitles (the narration spells them out for the voice)
FIGURES = [("ninety-nine point nine nine percent", "99.99%"), ("ninety-nine percent", "99%"),
           ("two hundred and forty-three", "243"), ("two hundred milliseconds", "200 milliseconds"),
           ("sixty percent", "60%"), ("ninety percent", "90%"), ("a twenty-eighth", "1/28"),
           ("twenty-eight", "28")]


def _figures(words):
    """Replace spelled-out numbers with figures, keeping the timing and trailing punctuation."""
    out, i = [], 0
    while i < len(words):
        for phrase, fig in FIGURES:
            want = phrase.split()
            got = [re.sub(r"[^a-z-]", "", w[0].lower()) for w in words[i:i + len(want)]]
            if got == want:
                tail = re.sub(r"^.*?([.,;:!?]*)$", r"\1", words[i + len(want) - 1][0])
                out.append([fig + tail, words[i][1], words[i + len(want) - 1][2]])
                i += len(want)
                break
        else:
            out.append(words[i])
            i += 1
    return out
# a line or cue can start comfortably on these
OPENERS = set("""and but or so because when if which that while until unless whether before after where who
whose whom instead then since though although""".split())


def _bare(w):
    return re.sub(r"[^a-z'-]", "", w.lower())


# terms and phrasal verbs that shouldn't be split across lines or cues
TOGETHER = {tuple(p.split()) for p in """control plane|data plane|availability zone|availability zones|load balancer
|connection pool|service level|level objective|request router|visibility timeout|message queue|blast radius
|shuffle sharding|graceful shutdown|abrupt shutdown|statically stable|constant work|fixed parameters
|engineered call|bimodal behaviour|monthly uptime|on-demand mode|take down|add up|picked up|pick up|falls back
|fall back|give up|carry on|back off|turned away|turns away|works out|stopped without|at least|such as
|for example|instead of|each other|day-to-day work|worst-case cost|key-value database|reads and|and writes""".replace("\n", "").split("|")}


def _category(words, k):
    """How natural a break after words[k] is: end, clause, opener, phrase or bad."""
    w = words[k][0]
    if w[-1] in ".!?":
        return "end"
    if w[-1] in ",;:":
        return "clause"
    nxt = _bare(words[k + 1][0]) if k + 1 < len(words) else ""
    if _bare(w) in CLINGY or (_bare(w), nxt) in TOGETHER:
        return "bad"
    if nxt in OPENERS:
        return "opener"
    return "phrase"


LINE_COST = {"end": 0, "clause": 1, "opener": 3, "phrase": 8, "bad": 100}
CUE_COST = {"end": 0, "clause": 2, "opener": 6, "phrase": 18, "bad": 60}


def _text(words):
    return " ".join(w[0] for w in words)


def lines(words):
    """The cue's text as one or two lines, and the cost of the break (None if it can't fit)."""
    text = _text(words)
    if len(text) <= MAX_LINE:
        return [text], 0
    best = None
    for k in range(len(words) - 1):
        a, b = _text(words[:k + 1]), _text(words[k + 1:])
        if len(a) > MAX_LINE or len(b) > MAX_LINE:
            continue
        cost = LINE_COST[_category(words, k)] + .08 * abs(len(a) - len(b))
        if best is None or cost < best[0]:
            best = (cost, [a, b])
    return (best[1], best[0]) if best else (None, None)


def _split_sentence(words):
    """Cheapest way to cut one sentence into cues that each fit on two lines."""
    n, inf = len(words), float("inf")
    best, back = [0] + [inf] * n, [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            chunk = words[i:j]
            if len(_text(chunk)) > 2 * MAX_LINE:
                break
            if j - i > 1 and chunk[-1][2] - chunk[0][1] > MAX_CUE_SECS:
                continue
            ls, lcost = lines(chunk)
            if ls is None or best[i] == inf:
                continue
            end = 0 if j == n else CUE_COST[_category(words, j - 1)]
            short = .5 * max(0, 20 - len(_text(chunk))) if j - i < n else 0
            c = best[i] + 3 + end + lcost + short
            if c < best[j]:
                best[j], back[j] = c, i
    out, j = [], n
    while j > 0:
        out.append(words[back[j]:j])
        j = back[j]
    return out[::-1]


def make_cues(words):
    """words: [text, start, end] with the script's spelling and punctuation → [(start, end, text)]."""
    sentences, cur = [], []
    for w in _figures(words):
        cur.append(w)
        if w[0].rstrip("\"”’)")[-1:] in ".!?":
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)
    chunks = [c for s in sentences for c in _split_sentence(s)]
    cues = []
    for n, c in enumerate(chunks):
        # stay up to a second after the words, for reading time, but never into the next cue
        start = c[0][1]
        limit = chunks[n + 1][0][1] - .08 if n + 1 < len(chunks) else c[-1][2] + 1.0
        end = min(c[-1][2] + 1.0, limit)
        end = max(end, min(start + MIN_CUE_SECS, limit))
        ls, _ = lines(c)
        cues.append((start, end, "\n".join(ls or [_text(c)])))
    return cues


def stamp(x):
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def write_srt(path, cues):
    with open(path, "w") as f:
        f.write("\n".join(f"{n + 1}\n{stamp(a)} --> {stamp(b)}\n{text}\n" for n, (a, b, text) in enumerate(cues)))
