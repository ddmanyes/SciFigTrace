# lcdda geom-9, isolated from mcp_second_brain/figures.py. MIT, see notices/lcdda.txt
import re
# ---------------------------------------------------------------------------
# Geometry-first figure detection
#
# A VLM asked for "normalised 0-1000 bbox" answers plausibly but not precisely,
# and a plausible box is a bad crop: slivers through a panel, captions cut in
# half, body text dragged in. The PDF already carries exact coordinates for
# every image and vector path it draws, so the box is read, not guessed. Ink is
# stamped onto a coarse grid, dilated so the panels of one figure fuse into one
# blob, connected-component labelled, tightened back onto the real rects, then
# grown to swallow the "Figure N." block underneath. The VLM keeps the jobs it
# is actually good at: reading a crop, and handling pages that are pure scans.
# ---------------------------------------------------------------------------

_GEOM_CELL = 2.0        # pt per grid cell
_GEOM_GAP = 16.0        # pt — ink closer than this belongs to the same figure
_GEOM_PAD = 4.0         # pt of breathing room around the final crop
_GEOM_MIN_SIDE = 55.0   # pt — below this a blob is furniture, not a figure
_GEOM_MIN_AREA = 9000.0  # pt^2
_CAPTION_GAP = 70.0     # pt — how far a caption may sit from its figure
_CROP_DPI = 200         # crops are rendered from the page, not from a page PNG
_MAX_PAGES = 20
_DETECTOR_VERSION = "geom-9"

_CAPTION_RE = re.compile(
    r"^\s*(fig(?:ure)?\.?\s*\d|table\s*\d|extended\s+data|"
    r"supplementary\s+(?:fig|table)|scheme\s*\d)",
    re.I,
)


def _text_blocks(page) -> list:
    return [b for b in page.get_text("blocks") if len(b) <= 6 or b[6] == 0]


def _prose_rects(page) -> list:
    """Body-text blocks: several lines of long lines. Axis labels never qualify."""
    import pymupdf as fitz

    out = []
    for b in _text_blocks(page):
        lines = [ln for ln in (b[4] or "").splitlines() if ln.strip()]
        if len(lines) >= 2 and sum(len(ln) for ln in lines) / len(lines) >= 45:
            out.append(fitz.Rect(b[:4]))
    return out


def _sized_blocks(page) -> list[tuple]:
    """(rect, dominant font size, text) per text block, in reading order."""
    import pymupdf as fitz

    out = []
    for b in page.get_text("dict").get("blocks", []):
        if b.get("type") != 0:
            continue
        sizes, txt = [], []
        for line in b.get("lines", []):
            for span in line.get("spans", []):
                sizes.append(round(span.get("size", 0.0), 1))
                txt.append(span.get("text", ""))
        if not sizes:
            continue
        size = max(set(sizes), key=sizes.count)
        out.append((fitz.Rect(b["bbox"]), size, "".join(txt).strip()))
    out.sort(key=lambda t: (round(t[0].y0, 1), round(t[0].x0, 1)))
    return out


_CAPTION_RUN_GAP = 14.0     # pt — continuation lines can sit 7pt apart, so the
                            # stop has to come from font size, not distance
_CAPTION_SIZE_TOL = 0.3     # a continuation matches its caption exactly; the
                            # body paragraph that used to creep in was 0.5 off


def _caption_run(blocks: list[tuple], start: int, figure_rect) -> tuple:
    """Absorb a caption's continuation blocks.

    A long caption is split into several blocks — "(A) ... (B) ..." each land
    separately — and only the first one starts with "Figure N.". The rest are
    recognised by sitting directly underneath at the same font size, which body
    text set in a different size will not match.
    """
    import pymupdf as fitz

    cap_rect, cap_size, cap_text = blocks[start]
    rect = fitz.Rect(cap_rect)
    parts = [cap_text]
    prev = cap_rect
    for r, size, text in blocks[start + 1:]:
        if abs(size - cap_size) > _CAPTION_SIZE_TOL:
            break
        if r.y0 - prev.y1 > _CAPTION_RUN_GAP or r.y1 <= prev.y0:
            break
        # Continuation lines align with the legend, not with the figure — a
        # legend is often set wider, or offset, from the figure it describes.
        span = min(r.x1, cap_rect.x1) - max(r.x0, cap_rect.x0)
        if span < 0.6 * min(r.width, cap_rect.width):
            break
        if _CAPTION_RE.match(text):
            break                       # the next figure's caption
        rect |= r
        parts.append(text)
        prev = r
    return rect, " ".join(" ".join(parts).split())[:500]


def _ink_rects(page) -> list:
    """Every mark the page draws, minus page furniture (rules, header/footer bits)."""
    import pymupdf as fitz

    pr = page.rect
    head, foot = pr.y0 + pr.height * 0.055, pr.y1 - pr.height * 0.055
    out = []
    for img in page.get_images(full=True):
        try:
            rects = page.get_image_rects(img[0])
        except Exception:
            continue
        for r in rects:
            r = fitz.Rect(r) & pr
            # No size gate here: publishers routinely slice one figure into
            # dozens of thin strips (273x10pt seen in the wild). Clustering
            # fuses them; the component gate below is what drops real icons.
            if r.width <= 4 or r.height <= 4:
                continue
            # A small image parked in the header or footer band is a masthead
            # logo, and counting it as figure ink pins the running head into
            # the crop above it.
            if r.height < 60 and (r.y1 < head or r.y0 > foot):
                continue
            out.append(r)
    for d in page.get_drawings():
        r = fitz.Rect(d["rect"]) & pr
        if r.is_empty or r.is_infinite or r.width <= 0 or r.height <= 0:
            continue
        if r.height < 3 and r.width > pr.width * 0.5:
            continue        # full-width rule
        if r.width < 3 and r.height > pr.height * 0.5:
            continue        # full-height rule
        if r.width < 1.5 and r.height < 1.5:
            continue
        # Only small marks get banished by band — a real figure may reach the edge.
        if r.height < 20 and (r.y1 < head or r.y0 > foot):
            continue
        out.append(r)
    return out


def _cluster_rects(items: list[tuple], pr) -> list[tuple]:
    """Dilated-grid connected components, each tightened back onto its own rects.

    Takes ``(rect, is_ink)`` pairs and returns ``(bbox, contains_ink)``. Label
    text is allowed to bridge and extend a component but can never constitute
    one on its own.
    """
    import pymupdf as fitz

    if not items:
        return []
    rects = [r for r, _ink in items]
    cell = _GEOM_CELL
    nx = max(1, int(pr.width / cell) + 2)
    ny = max(1, int(pr.height / cell) + 2)
    grid = bytearray(nx * ny)
    d = int(_GEOM_GAP / cell / 2)

    for r in rects:
        x0 = max(0, int((r.x0 - pr.x0) / cell) - d)
        x1 = min(nx - 1, int((r.x1 - pr.x0) / cell) + d)
        y0 = max(0, int((r.y0 - pr.y0) / cell) - d)
        y1 = min(ny - 1, int((r.y1 - pr.y0) / cell) + d)
        for y in range(y0, y1 + 1):
            row = y * nx
            grid[row + x0:row + x1 + 1] = b"\x01" * (x1 - x0 + 1)

    label = [0] * (nx * ny)
    comp = 0
    for start in range(nx * ny):
        if not grid[start] or label[start]:
            continue
        comp += 1
        stack = [start]
        label[start] = comp
        while stack:
            i = stack.pop()
            y, x = divmod(i, nx)
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yy, xx = y + dy, x + dx
                if 0 <= yy < ny and 0 <= xx < nx:
                    j = yy * nx + xx
                    if grid[j] and not label[j]:
                        label[j] = comp
                        stack.append(j)

    boxes: dict[int, object] = {}
    ink_boxes: dict[int, object] = {}
    for r, is_ink in items:
        cx = min(nx - 1, max(0, int(((r.x0 + r.x1) / 2 - pr.x0) / cell)))
        cy = min(ny - 1, max(0, int(((r.y0 + r.y1) / 2 - pr.y0) / cell)))
        cid = label[cy * nx + cx]
        if not cid:
            continue
        boxes[cid] = (boxes[cid] | r) if cid in boxes else fitz.Rect(r)
        if is_ink:
            ink_boxes[cid] = (ink_boxes[cid] | r) if cid in ink_boxes else fitz.Rect(r)
    return [(b, ink_boxes.get(cid)) for cid, b in boxes.items()]


# "Table 1 presents the mechanisms..." is a sentence about a table, not a
# table's caption. Left unfiltered, such a paragraph seeds a region and the
# whole column of body text is delivered as a figure. The giveaway is the
# reporting verb straight after the label — a real caption names its subject.
_INTEXT_REF_RE = re.compile(
    r"^\s*(?i:(?:fig(?:ure)?\.?|table|scheme))\s*s?\d+\s*"
    r"(?i:presents?|presented|shows?|shown|demonstrates?|demonstrated|illustrates?|"
    r"illustrated|provides?|provided|summari[sz]es?|lists?|listed|describes?|described|"
    r"indicates?|gives?|reports?|displays?|depicts?|contains?|compares?|highlights?|"
    r"outlines?|details?|and|are|is|was|were|can|may|shall|also|further|above|below)\b"
)


_TABLE_RE = re.compile(r"^\s*(table|supplementary\s+table|extended\s+data\s+table)\s*\d", re.I)
_TABLE_RUN_GAP = 24.0    # pt — measured intra-table row gaps reach 22pt,
                         # so the stop has to come from font size, not distance


def _text_table_region(blocks: list[tuple], start: int, prose: list) -> object:
    """Build a table's rect from text alone.

    Journals typeset many tables with no ruling lines at all — no drawings, no
    images, nothing for the ink clustering to find. Such a table is a "Table N"
    caption followed by a run of short-lined blocks in the same column, ending
    where real prose resumes.
    """
    import pymupdf as fitz

    cap_rect, cap_size, _cap_text = blocks[start]
    rect = fitz.Rect(cap_rect)
    prev = cap_rect
    row_left: set[float] = {round(cap_rect.x0, 1)}   # rows line up under the title
    for r, size, text in blocks[start + 1:]:
        if r.y0 < prev.y1 - 2:
            continue                    # sits alongside, not below — other column
        # Rows are often a hair wider than the caption, so overlap decides the
        # column, not containment.
        overlap = min(r.x1, cap_rect.x1) - max(r.x0, cap_rect.x0)
        if overlap < 0.6 * min(r.width, cap_rect.width):
            continue
        if r.y0 - prev.y1 > _TABLE_RUN_GAP:
            break                       # the table ended some blocks ago
        if abs(size - cap_size) > 1.2:
            break                       # body text is set larger than the table
        if _CAPTION_RE.match(text):
            break                       # the next figure or table
        # A wide cell can read as prose by length alone. Rows line up on the
        # left edge, so an aligned block is a row however long its text is.
        aligned = any(abs(r.x0 - x) <= 6 for x in row_left)
        if not aligned and any((r & pr).get_area() > r.get_area() * 0.8 for pr in prose):
            break                       # body text resumed
        rect |= r
        row_left.add(round(r.x0, 1))
        prev = r
    return rect


def _label_rects(page, prose: list, blocks: list[tuple]) -> list:
    """Text that belongs to a figure — panel letters, axis labels, legends.

    Figure-internal text draws no ink, so without it a vector figure's panels
    never fuse into one blob and its labels fall outside the crop. Body prose
    is excluded (it is not part of any figure) and so are captions, which are
    attached afterwards by their own rule.
    """
    pr = page.rect
    head, foot = pr.y0 + pr.height * 0.055, pr.y1 - pr.height * 0.055
    sizes = sorted(s for _r, s, _t in blocks if s > 0)
    median = sizes[len(sizes) // 2] if sizes else 0.0
    out = []
    for r, size, text in blocks:
        if not text or _CAPTION_RE.match(text):
            continue
        if r.y1 < head or r.y0 > foot:
            continue
        # Section headings are set well above body size and belong to the
        # article, not to any figure — letting one in drags the next section
        # into the crop.
        if median and size >= median * 1.4:
            continue
        if any((r & p).get_area() > r.get_area() * 0.5 for p in prose):
            continue
        out.append(r)
    return out


_OVERLAP_MERGE = 0.5    # fraction of the smaller rect that forces a merge
_INK_COVERAGE = 0.2     # ink must span this fraction of a component to be a figure


def _merge_overlapping(rects: list) -> list:
    """Fuse components that share most of the smaller one's area.

    Two crops covering the same ink are always wrong — one figure delivered
    twice, the panel it shares shown out of context. Whitespace inside a dense
    multi-panel figure can leave such components unconnected on the grid, so
    they are reconciled here on the finished boxes.
    """
    import pymupdf as fitz

    out = [fitz.Rect(r) for r in rects]
    changed = True
    while changed:
        changed = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                a, b = out[i], out[j]
                inter = (a & b).get_area()
                if inter <= 0:
                    continue
                if inter >= _OVERLAP_MERGE * min(a.get_area(), b.get_area()):
                    out[i] = a | b
                    del out[j]
                    changed = True
                    break
            if changed:
                break
    return out


_STACK_GAP = 40.0       # pt between two halves of one figure
_STACK_OVERLAP = 0.6    # fraction of the narrower one that must line up


def _merge_stacked(rects: list, caption_rects: list) -> list:
    """Rejoin panels of one figure that the grid left unconnected.

    Dense multi-panel figures leave gutters wider than the dilation, and the
    nearest ink across a gutter is rarely in the same column, so two halves of
    one figure can stay apart. They are rejoined when one sits directly above
    the other with no caption in the gutter — two stacked *figures* always have
    the upper one's caption between them, and that is the guard.
    """
    import pymupdf as fitz

    out = [fitz.Rect(r) for r in rects]
    changed = True
    while changed:
        changed = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                a, b = out[i], out[j]
                top, bot = (a, b) if a.y1 <= b.y1 else (b, a)
                gap = bot.y0 - top.y1
                if gap > _STACK_GAP:
                    continue
                if min(a.x1, b.x1) - max(a.x0, b.x0) < _STACK_OVERLAP * min(a.width, b.width):
                    continue
                # Overlapping vertically leaves no gutter, so there is nothing a
                # caption could sit in — they are one figure by construction.
                if gap > 0 and any(top.y1 - 2 <= c.y0 and c.y1 <= bot.y0 + 2
                                   and min(c.x1, top.x1) > max(c.x0, top.x0)
                                   for c in caption_rects):
                    continue        # a caption in the gutter = two figures
                out[i] = a | b
                del out[j]
                changed = True
                break
            if changed:
                break
    return out


def _merge_overlapping_dicts(dets: list[dict]) -> list[dict]:
    """Same rule as _merge_overlapping, applied once captions have grown the rects."""
    import pymupdf as fitz

    out = [dict(d) for d in dets]
    changed = True
    while changed:
        changed = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                a, b = out[i]["rect"], out[j]["rect"]
                inter = (a & b).get_area()
                if inter <= 0 or inter < _OVERLAP_MERGE * min(a.get_area(), b.get_area()):
                    continue
                out[i] = {
                    "rect": fitz.Rect(a) | b,
                    "caption": out[i]["caption"] or out[j]["caption"],
                }
                del out[j]
                changed = True
                break
            if changed:
                break
    return out


# Publisher furniture: text that appears in front/back matter and essentially
# never inside a scientific figure.
_FURNITURE_RE = re.compile(
    r"open\s+access|edited\s+by|reviewed\s+by|correspondence|check\s+for\s+updates|"
    r"contents\s+lists\s+available|journal\s+homepage|sciencedirect|submit\s+your\s+manuscript|"
    r"publish\s+your\s+work|table\s+of\s+contents|all\s+rights\s+reserved|creative\s+commons|"
    r"this\s+is\s+an\s+open|copyright|citation|received|accepted|published|"
    r"declaration\s+of\s+competing|conflict\s+of\s+interest|issn|editorial\s+board",
    re.I,
)
# Any figure/table label anywhere in a region's text — "Table S1" counts.
_ANY_LABEL_RE = re.compile(r"(?:fig(?:ure)?\.?|table|scheme|box|panel)\s*s?\d", re.I)
# Running heads and page furniture that ride along the top edge of a crop.
_RUNNING_HEAD_RE = re.compile(
    r"^(?:\d{1,4}|.*\bet\s+al\.?|.*page\s+\d+\s+of\s+\d+.*|"
    r"(?:https?://|www\.).*|.*\bdoi:.*)$",
    re.I,
)
_TEXT_DOMINATED = 0.6   # fraction of a region's area covered by text


def _region_text(rect, blocks: list[tuple]) -> tuple[float, str, bool]:
    """Text coverage, concatenated text, and whether the page's largest type is inside."""
    biggest = max((s for _r, s, _t in blocks), default=0.0)
    area = 0.0
    words: list[str] = []
    has_biggest = False
    for br, size, text in blocks:
        inter = (rect & br).get_area()
        if inter <= 0:
            continue
        area += inter
        words.append(text)
        if size >= biggest - 0.1:
            has_biggest = True
    cov = min(area / rect.get_area(), 1.0) if rect.get_area() else 0.0
    return cov, " ".join(words), has_biggest


def _is_page_furniture(page, page_no: int, rect, caption: str, blocks: list[tuple],
                       ink: list | None = None) -> bool:
    """Is this region publisher furniture rather than a figure?

    Mastheads, title blocks, front-matter sidebars, adverts and contents pages
    are big tidy rectangles, so every geometric test waves them through. What
    separates them is what they say and where they sit. A region that carries a
    real caption is never furniture.
    """
    if caption:
        return False
    ink = ink or []
    cov, text, has_biggest = _region_text(rect, blocks)
    if _FURNITURE_RE.search(text):
        return True
    if page_no <= 1 and has_biggest and cov > 0.05:
        return True        # contains the page's largest type = the title block
    if page_no <= 1 and rect.get_area() >= 0.9 * page.rect.get_area():
        return True        # a whole cover page
    if cov >= _TEXT_DOMINATED and not _ANY_LABEL_RE.search(text):
        return True        # a slab of text with no figure or table label
    # A single box enclosing most of the region, with the article's text inside
    # it, is a page frame — journals draw them, and a figure never looks like
    # one: real figures carry many marks, or a raster whose labels are baked in.
    inside = [i for i in ink if (rect & i).get_area() > 0]
    if (len(inside) == 1 and (rect & inside[0]).get_area() > 0.85 * rect.get_area()
            and cov >= 0.35 and not _ANY_LABEL_RE.search(text)):
        return True
    # A text band across the top of the opening page is the title block, even
    # when the title is not the largest type on the page.
    if page_no <= 1 and rect.y0 <= page.rect.y0 + page.rect.height * 0.25 and cov >= 0.3:
        return True
    return False


def _trim_foreign_text(rect, caption_rect, prose: list, ink: list, is_table: bool):
    """Pull the bottom edge back above body prose that follows the caption.

    A figure crop must not end in a paragraph of the article's text. The rule is
    deliberately narrow, because two things look exactly like body prose and
    must survive: the caption itself, and the rows of a table. So it only fires
    below an attached caption, and never on a table.
    """
    import pymupdf as fitz

    out = fitz.Rect(rect)
    if is_table:
        return out
    if caption_rect is None:
        # No caption to anchor on, so the figure's own ink is the floor:
        # prose entirely below the last mark cannot belong to the figure.
        inside = [i for i in ink if (out & i).get_area() > 0]
        if not inside:
            return out
        floor = max(i.y1 for i in inside)
        for p in sorted(prose, key=lambda r: -r.y0):
            if p.y0 > floor + 2 and out.y0 < p.y0 < out.y1:
                out.y1 = min(out.y1, p.y0 - 2)
        return out
    for p in sorted(prose, key=lambda r: -r.y0):
        if p.y0 < caption_rect.y1 - 2:
            continue                            # at or above the caption
        if p.y0 <= out.y0 or p.y0 >= out.y1:
            continue
        if (p & caption_rect).get_area() > 0.3 * p.get_area():
            continue                            # that is the caption itself
        if any(i.y0 >= p.y1 - 2 and (out & i).get_area() > 0 for i in ink):
            continue                            # real figure content below it
        out.y1 = min(out.y1, p.y0 - 2)
    return out


def _trim_running_head(rect, blocks: list[tuple], ink: list):
    """Drop a running head or page number riding on the top edge."""
    import pymupdf as fitz

    out = fitz.Rect(rect)
    inside = sorted((b for b in blocks if (out & b[0]).get_area() > 0.5 * b[0].get_area()),
                    key=lambda b: b[0].y0)
    for br, _size, text in inside:
        line = " ".join(text.split())
        if not line or not _RUNNING_HEAD_RE.match(line):
            break
        # Only ink that carries on BELOW the line counts as the figure reaching
        # up here. A masthead logo or a header rule sits level with the running
        # head and stops there, and must not pin it into the crop.
        if any((out & i).get_area() > 0 and i.y1 > br.y1 + 4 and i.y0 < br.y1
               for i in ink):
            break                               # figure content up there too
        out.y0 = max(out.y0, br.y1 + 2)
    return out


_STRADDLE_INSIDE = 0.5    # a block at least this far inside must not be cut
_STRADDLE_MAX = 120.0     # pt of growth allowed in any one direction


def _expand_to_whole_blocks(rect, blocks: list[tuple], prose: list, pr):
    """Never leave a line of text sliced by the crop boundary.

    A block mostly inside the crop but crossing its edge is a table row or a
    caption line the boundary cut through, and half a row is worse than none.
    Body prose is excluded: keeping that out is what the trims are for.
    """
    import pymupdf as fitz

    out = fitz.Rect(rect)
    for _ in range(2):          # growing can bring another clipped block inside
        grew = False
        for br, _s, _t in blocks:
            inter = (out & br).get_area()
            if inter <= 0 or inter >= br.get_area() - 1:
                continue
            if inter < _STRADDLE_INSIDE * br.get_area():
                continue
            # A figure legend routinely reads as prose too (several lines, long
            # average length), and legends are exactly the case this function
            # exists for — so a caption must survive the prose exclusion even
            # though it looks like one. An in-text reference ("Table 1 shows...")
            # matches the caption pattern but is body text, and still belongs to
            # the trims, not to this expansion.
            is_caption = _CAPTION_RE.match(_t) and not _INTEXT_REF_RE.match(_t)
            if not is_caption and any((br & p).get_area() > 0.5 * br.get_area() for p in prose):
                continue
            if (br.x0 < out.x0 - _STRADDLE_MAX or br.x1 > out.x1 + _STRADDLE_MAX
                    or br.y0 < out.y0 - _STRADDLE_MAX or br.y1 > out.y1 + _STRADDLE_MAX):
                continue
            out |= br
            grew = True
        if not grew:
            break
    return out & pr


_LABEL_NUM_RE = re.compile(r"(?i:(?:fig(?:ure)?\.?|table|scheme))\s*(s?\d+)")


def _trim_side_prose(rect, caption_rect, prose: list, ink: list):
    """Pull a side edge in off a neighbouring column of body text.

    A figure or table set into one column of a two-column page can have the
    facing column of prose swept in beside it. The vertical trims never see
    this, because the prose sits level with the figure rather than below it.
    """
    import pymupdf as fitz

    out = fitz.Rect(rect)
    if caption_rect is None:
        return out
    for p in sorted(prose, key=lambda r: -r.get_area()):
        # A neighbouring column is clipped by the crop edge, so only part of it
        # is inside — requiring most of it would never match.
        if (out & p).get_area() < 0.2 * p.get_area():
            continue
        if min(p.x1, caption_rect.x1) - max(p.x0, caption_rect.x0) > 0:
            continue                    # shares the caption's column
        if p.x0 >= caption_rect.x1:     # prose to the right
            cut = p.x0 - 2
            if any((out & i).get_area() > 0 and i.x1 > cut for i in ink):
                continue
            out.x1 = min(out.x1, cut)
        elif p.x1 <= caption_rect.x0:   # prose to the left
            cut = p.x1 + 2
            if any((out & i).get_area() > 0 and i.x0 < cut for i in ink):
                continue
            out.x0 = max(out.x0, cut)
    return out


def _split_on_distinct_captions(rect, blocks: list[tuple], ink: list) -> list:
    """Cut a region carrying two differently-numbered captions into two.

    Two figures printed side by side can land in one component, which delivers
    both as a single crop and gives one of them the other's legend. Two
    captions with different numbers inside one region is the giveaway; a
    "Continued" carries the same number and must not trigger a split.
    """
    import pymupdf as fitz

    # Legends sit below their figure and are attached later, so the component
    # itself does not contain them yet — look into the band underneath it too.
    reach = fitz.Rect(rect.x0 - 8, rect.y0 - 8, rect.x1 + 8, rect.y1 + _CAPTION_GAP)
    caps = []
    for br, _s, text in blocks:
        if not _CAPTION_RE.match(text):
            continue
        if (reach & br).get_area() < 0.5 * br.get_area():
            continue
        m = _LABEL_NUM_RE.search(text)
        if m:
            caps.append((br, m.group(1).lower()))
    if len({n for _b, n in caps}) < 2:
        return [rect]

    xs = [(b.x0 + b.x1) / 2 for b, _n in caps]
    ys = [(b.y0 + b.y1) / 2 for b, _n in caps]
    horizontal = (max(xs) - min(xs)) >= (max(ys) - min(ys))
    caps.sort(key=lambda c: (c[0].x0 if horizontal else c[0].y0))

    cuts = []
    for (a, _na), (b, _nb) in zip(caps, caps[1:]):
        cuts.append(((a.x1 + b.x0) / 2) if horizontal else ((a.y1 + b.y0) / 2))

    bounds = [rect.x0 if horizontal else rect.y0] + cuts + [rect.x1 if horizontal else rect.y1]
    out = []
    for lo, hi in zip(bounds, bounds[1:]):
        slab = (fitz.Rect(lo, rect.y0, hi, rect.y1) if horizontal
                else fitz.Rect(rect.x0, lo, rect.x1, hi))
        held = [i for i in ink if (slab & i).get_area() > 0.5 * i.get_area()]
        held += [b for b, _n in caps if (slab & b).get_area() > 0.5 * b.get_area()]
        if not held:
            continue
        piece = fitz.Rect(held[0])
        for h in held[1:]:
            piece |= h
        piece = (piece + (-_GEOM_PAD, -_GEOM_PAD, _GEOM_PAD, _GEOM_PAD)) & rect
        if piece.width >= _GEOM_MIN_SIDE and piece.height >= _GEOM_MIN_SIDE:
            out.append(piece)
    return out if len(out) > 1 else [rect]


def _detect_figures_geometric(page, page_no: int = 0) -> list[dict]:
    """Figures on one page as {"rect": fitz.Rect (PDF points), "caption": str}."""
    import pymupdf as fitz

    pr = page.rect
    prose = _prose_rects(page)
    blocks = _sized_blocks(page)
    ink = _ink_rects(page)
    items = [(r, True) for r in ink]
    items += [(r, False) for r in _label_rects(page, prose, blocks)]

    kept = []
    for r, ink_box in _cluster_rects(items, pr):
        # A figure is mostly ink. Front-matter sidebars and end-of-paper
        # declarations are blocks of short lines carrying one stray glyph — an
        # envelope, an ORCID mark — so "contains some ink" is not enough; the
        # ink has to span the region.
        if ink_box is None or ink_box.get_area() < _INK_COVERAGE * r.get_area():
            continue
        if r.width < _GEOM_MIN_SIDE or r.height < _GEOM_MIN_SIDE:
            continue
        if r.get_area() < _GEOM_MIN_AREA:
            continue
        # Mostly body text underneath -> decorated prose, not a figure.
        if sum((r & p).get_area() for p in prose) > r.get_area() * 0.55:
            continue
        kept.append(r)

    cap_idx = [i for i, (_r, _s, t) in enumerate(blocks)
               if _CAPTION_RE.match(t) and not _INTEXT_REF_RE.match(t)]
    kept = _merge_overlapping(kept)
    kept = _merge_stacked(kept, [blocks[i][0] for i in cap_idx])
    split: list = []
    for r in kept:
        split.extend(_split_on_distinct_captions(r, blocks, ink))
    kept = split

    used: set[int] = set()
    out: list[dict] = []
    for r in kept:
        # A figure legend sits BELOW its figure and a table caption ABOVE its
        # table. Taking whichever is nearest in either direction hands a
        # figure's legend to the next figure that starts right under it.
        best, best_score = None, _CAPTION_GAP
        for i in cap_idx:
            if i in used:
                continue
            cr, _sz, ctext = blocks[i]
            if cr.x1 < r.x0 - 12 or cr.x0 > r.x1 + 12:
                continue        # different column
            wants_above = bool(_TABLE_RE.match(ctext))
            if cr.y0 >= r.y1:                       # caption below the region
                dv, wrong_side = cr.y0 - r.y1, wants_above
            elif cr.y1 <= r.y0:                     # caption above the region
                dv, wrong_side = r.y0 - cr.y1, not wants_above
            elif r.y0 <= cr.y0 and cr.y1 <= r.y1:
                # A table's title often sits inside its own ruled block. Skipping
                # that case left the region with no caption to anchor the trims on.
                dv, wrong_side = 0.0, False
            else:
                # Whatever is left overlaps the region without sitting cleanly
                # below, above, or fully inside it — a caption straddling the
                # region's own edge, e.g. the figure's ink already reaching a
                # few points into the legend. There is no other figure this
                # caption could belong to, so it is treated like containment
                # rather than dropped.
                dv, wrong_side = 0.0, False
            score = dv + (_CAPTION_GAP if wrong_side else 0)
            if 0 <= score < best_score:
                best, best_score = i, score
        caption = ""
        cap_rect = None
        if best is not None:
            used.add(best)
            cap_rect, caption = _caption_run(blocks, best, r)
            r = r | cap_rect
        r = _expand_to_whole_blocks(r, blocks, prose, pr)
        r = _trim_foreign_text(r, cap_rect, prose, ink, bool(_TABLE_RE.match(caption)))
        r = _trim_side_prose(r, cap_rect, prose, ink)
        r = _trim_running_head(r, blocks, ink)
        if r.width < _GEOM_MIN_SIDE or r.height < _GEOM_MIN_SIDE:
            continue
        rect = (fitz.Rect(r) + (-_GEOM_PAD, -_GEOM_PAD, _GEOM_PAD, _GEOM_PAD)) & pr
        if _is_page_furniture(page, page_no, rect, caption, blocks, ink):
            continue
        out.append({"rect": rect, "caption": caption})

    for i in cap_idx:
        if i in used or not _TABLE_RE.match(blocks[i][2]):
            continue
        r = _text_table_region(blocks, i, prose)
        r = _expand_to_whole_blocks(r, blocks, prose, pr)
        r = _trim_side_prose(r, blocks[i][0], prose, ink)
        if r.width < _GEOM_MIN_SIDE or r.height < _GEOM_MIN_SIDE:
            continue
        if r.get_area() < _GEOM_MIN_AREA:
            continue
        rect = (fitz.Rect(r) + (-_GEOM_PAD, -_GEOM_PAD, _GEOM_PAD, _GEOM_PAD)) & pr
        cap_text = " ".join(blocks[i][2].split())[:500]
        if _is_page_furniture(page, page_no, rect, cap_text, blocks, ink):
            continue
        out.append({"rect": rect, "caption": cap_text})

    out = _merge_overlapping_dicts(out)
    out.sort(key=lambda d: (round(d["rect"].y0, 1), round(d["rect"].x0, 1)))
    return out


def _page_is_scan(page) -> bool:
    """One big image and no extractable text: geometry has nothing to read here.

    A page with no figures at all is NOT a scan — it is just a page with no
    figures, and sending it to the VLM would buy nothing.
    """
    import pymupdf as fitz

    if len(page.get_text("text").strip()) >= 200:
        return False
    area = page.rect.get_area()
    for img in page.get_images(full=True):
        try:
            rects = page.get_image_rects(img[0])
        except Exception:
            continue
        if any(fitz.Rect(r).get_area() > area * 0.8 for r in rects):
            return True
    return False
