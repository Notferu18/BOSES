"""Word-level language identification for Bisaya (Cebuano) / Filipino / English classroom speech.

Why not one off-the-shelf detector: Whisper has no Cebuano, and sentence-level detectors (fastText, langid)
cannot see code-switching inside one sentence. BOSES therefore labels EVERY WORD and reports
percentages of words. The method, in four layers:

  1. Marker lexicons   function words that belong to only one language (kaayo, nga, ug / ngayon, yung, ay / the, is)
  2. Corpus evidence   English and Filipino word frequencies (wordfreq) + the Cebuano root dictionary
                       (cebuano-stemmer, the same one used by the spelling check) with affix stripping
  3. Character model   a trigram naive-Bayes trained from those lexicons, used only for words nobody knows
                       (e.g. a misspelt Bisaya word from Whisper); such words are flagged as "guess"
  4. Context smoothing a 3-state Viterbi pass (sticky transitions) so ambiguous shared words
                       (ang, sa, na, ako, ...) take the language of their neighbours

Numbers, names and fillers with no evidence are left "unclassified" and excluded from the percentages;
the coverage figure says how many words were labelled.
"""
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

LANGS = ("ceb", "fil", "eng")
LABEL = {"ceb": "Bisaya", "fil": "Filipino", "eng": "English"}
ROOTS_FILE = Path(__file__).resolve().parent.parent / "dictionary" / "cebuano_roots.txt"
TOKEN = re.compile(r"[A-Za-zÑñ]+(?:['’\-][A-Za-zÑñ]+)*")

# ---- 1. marker lexicons -------------------------------------------------------------------------------
CEB = set("""kaayo kay nga ug og naa naay wala walay dili unsa unsay unsaon ngano nganong asa kinsa kinsay karon karong
gyud lagi ra pud usab mao maoy atong akong imong among amo niini kini kana kanang adto ayaw bisan murag unya kanus-a
pila diay nako nimo niya namo nato ninyo nila ko ka mi ta kamo mo ani ana ato ako imo iya sila kita kamo sab man
kinahanglan kinahanglang bay gikan hangtod samtang aron tungod busa gani basta tan-awa tan-aw
nahibalo nasabtan sabton sabot kasabot lisod sayon dako gamay daghan gamay maayo maayong buntag hapon gabii
salamat palihug pasayloa karon-karon ingon giingon gihapon gihapon dayon dayun unta kuno kunuhay bitaw tay
nay kay naku nindot lagi uy oy nahuman humana gamita gamit gigamit makita makasulti nakahibalo kagahapon
pagtuon tun-an tun an balay oras bata estudyante leksyon duha usa tulo upat lima unom pito walo siyam napulo
mobalik mogamit nagpasabot kahulugan koleksyon nagtuon nagtuo pagsaba mausab puy-anan hinay-hinay
maghunahuna pangutana sagot sayop sayup mahimo makahimo dili-dili""".replace("(?)", "").split())

FIL = set("""ikaw siya kayo ito iyon iyan yung yan po opo hindi ngayon dahil kasi naman din rin bakit ano saan sino
kailan paano talaga sige mayroon meron nasa namin natin ninyo inyo inyong nating tayo tayong amin
kanina kahapon bukas mamaya tapos pagkatapos bago habang kung kapag pag mas masyado sobra grabe
sana siguro baka puwede pwede dapat kailangan kailangang lahat ibang ibig sabihin umaga tanghali gabi 
magandang tungkol hakbang paglutas problema isang gumagana gumawa gagamitin ulit susunod ating
nakakapasa nakapasa napakahirap madali mahirap ipakita ipapakita ihanda isara munang magkita nasaan
yata raw daw pala anak ate kuya ayos kayong gustong sumagot pumunta huling ulitin
aral mag-aral nagturo turo""".replace("(?)", "").split())
FIL -= {"ninyo", "inyo", "inyong", "para", "minuto"}

SHARED_CF = set("""ang ng sa na at ni mga ako sila kita man mo ka mi ta ko lang pero ba una pa may ito siya kami naman si uy oy
ninyo inyo inyong para minuto salamat pasensya hala sige sagot oras papel miyembro ihanda ipasa kanina bukas
sigurado problema oo hindi-ba""".split())
_KEEP = {"ninyo", "inyo", "inyong", "para", "minuto", "salamat", "pasensya", "hala", "sige", "sagot", "oras", "papel",
         "miyembro", "ihanda", "ipasa", "kanina", "bukas", "sigurado", "problema", "oo",
         "ko", "mo", "ka", "mi", "ta", "ako", "sila", "kita", "man", "ni", "mga", "na", "may", "pa", "lang", "ba", "una",
         "ito", "siya", "kami", "naman", "si", "sa", "ang", "ng", "at", "pero", "tayo", "uy", "oy", "wala"}
SHARED_CF -= (CEB | FIL) - _KEEP
CEB -= _KEEP
FIL -= _KEEP

ENG_FUNC = set("""the a an is are was were be been am it its this that these those and or but if so of to in on at for with
from by as not no yes you your we our they them their he she his her i me my what when where why how who which will
would can could should shall do does did done have has had just also then than there here about into over under
please okay ok let's lets everyone remember before after until next first last now today tomorrow""".split())

AFFIX = ("pagka", "mag", "nag", "pag", "mang", "nang", "gina", "gi", "ma", "mo", "mi", "na", "ni", "i", "ipa", "ka",
         "pa", "ga", "um", "in")
SUFFIX = ("hon", "han", "on", "an", "a", "ng", "ay", "un", "nun")

# ---- evidence sources ---------------------------------------------------------------------------------
_wf = None          # wordfreq.zipf_frequency once loaded
_wf_tried = False
_roots = None
_nb = None


def _zipf(word, lang):
    global _wf, _wf_tried
    if not _wf_tried:
        _wf_tried = True
        try:
            from wordfreq import zipf_frequency
            _wf = zipf_frequency
        except Exception:
            _wf = None
    return _wf(word, lang) if _wf else 0.0


def have_wordfreq() -> bool:
    _zipf("test", "en")
    return bool(_wf)


def roots():
    global _roots
    if _roots is None:
        _roots = set()
        if ROOTS_FILE.exists():
            for w in ROOTS_FILE.read_text(encoding="utf-8").split():
                w = w.lower()
                if w.isalpha() and len(w) >= 3:
                    _roots.add(w)
    return _roots


def have_roots() -> bool:
    return len(roots()) > 1000


def _grams(w):
    w = f"^{w}$"
    return [w[i:i + 3] for i in range(len(w) - 2)]


def _train_nb():
    """Trigram counts from the three lexicons. Only words that clearly belong to one language are used."""
    global _nb
    if _nb is not None:
        return _nb
    cnt = {l: Counter() for l in LANGS}
    try:
        from wordfreq import top_n_list
        en_words = top_n_list("en", 30000)
        fil_words = top_n_list("fil", 20000)
    except Exception:
        en_words, fil_words = [], []
    for w in en_words:
        if w.isalpha() and len(w) > 2 and _zipf(w, "en") > _zipf(w, "fil") + 0.4:
            cnt["eng"].update(_grams(w))
    for w in fil_words:
        if w.isalpha() and len(w) > 2 and _zipf(w, "fil") > _zipf(w, "en") + 1.0 and w not in roots():
            cnt["fil"].update(_grams(w))
    for w in roots():
        if len(w) > 3 and _zipf(w, "en") < 2.0:
            cnt["ceb"].update(_grams(w))
    tot = {l: sum(c.values()) or 1 for l, c in cnt.items()}
    vocab = len(set().union(*[set(c) for c in cnt.values()])) or 1
    _nb = (cnt, tot, vocab)
    return _nb


def _nb_post(word):
    cnt, tot, vocab = _train_nb()
    if not any(tot[l] > 1 for l in LANGS):
        return None
    ll = {}
    for l in LANGS:
        ll[l] = sum(math.log((cnt[l][g] + 0.5) / (tot[l] + 0.5 * vocab)) for g in _grams(word))
    m = max(ll.values())
    p = {l: math.exp(ll[l] - m) for l in LANGS}
    s = sum(p.values())
    return {l: p[l] / s for l in LANGS}


def _ceb_stem_hit(w):
    """True if stripping common Cebuano affixes leaves a known root (min. length 4 to avoid noise)."""
    r = roots()
    if w in r and len(w) >= 4:
        return 1.0
    if not r:
        return 0.0
    cands = {w}
    for a in AFFIX:
        if w.startswith(a) and len(w) - len(a) >= 4:
            cands.add(w[len(a):])
    more = set()
    for c in cands:
        for s in SUFFIX:
            if c.endswith(s) and len(c) - len(s) >= 4:
                more.add(c[:-len(s)])
        if len(c) >= 8 and c[:2] == c[2:4]:  # reduplication: tuntun -> tun
            more.add(c[2:])
        if len(c) >= 6 and c[:3] == c[3:6]:
            more.add(c[3:])
    cands |= more
    cands.discard(w)
    return 0.8 if any(c in r and len(c) >= 4 for c in cands) else (1.0 if w in r and len(w) == 3 else 0.0) * 0.5


def _split_hyphen(tok):
    """mag-submit -> ('mag', 'submit'); Cebuano/Filipino prefix + stem. Returns the stem to be judged."""
    parts = re.split(r"['’\-]", tok)
    parts = [p for p in parts if p]
    if len(parts) > 1 and parts[0] in {"mag", "nag", "pag", "gi", "i", "ma", "mo", "mi", "na", "ni", "ka", "pa", "ipa",
                                       "gina", "nagpa", "magpa", "pang", "mang", "nang", "ga"}:
        return parts[-1]
    return None


_ENG_VERB_PREFIX = ("nag", "mag", "gina", "gi", "pag", "mo", "ma", "i", "ipa", "nagpa", "magpa", "um", "in")


def _agglutinated_english(w):
    """nagrepeat, magdiscuss, nagre-reference: Cebuano/Filipino verb prefix + English stem."""
    for p in sorted(_ENG_VERB_PREFIX, key=len, reverse=True):
        if w.startswith(p) and len(w) - len(p) >= 4:
            stem = w[len(p):]
            for s in (stem, stem[2:] if stem[:2] == "re" and len(stem) > 6 else None):
                if s and _zipf(s, "en") >= 3.3 and _zipf(s, "fil") < _zipf(s, "en") + 1.0 and s not in roots():
                    return True
    return False


def emission(word):
    """Return (probs{lang:p} or None, kind). kind in marker|shared|corpus|affix|guess|none."""
    w = word.lower().strip("'’-")
    if not w or len(w) == 1 and w not in ("i", "a"):
        return None, "none"
    stem = _split_hyphen(w)
    if stem:
        e, k = emission(stem)
        return e, ("affix" if e else k)
    w = w.replace("-", "").replace("'", "").replace("’", "")
    if w in SHARED_CF:  # belongs to Bisaya or Filipino, never English: context decides which
        return {"ceb": .495, "fil": .495, "eng": .01}, "shared"
    if w in ENG_FUNC:
        return {"ceb": .03, "fil": .03, "eng": .94}, "marker"
    if w in CEB:
        return {"ceb": .90, "fil": .06, "eng": .04}, "marker"
    if w in FIL:
        return {"ceb": .06, "fil": .90, "eng": .04}, "marker"
    en, fl = _zipf(w, "en"), _zipf(w, "fil")
    in_root = w in roots() and len(w) >= 4
    ceb_ev = _ceb_stem_hit(w) if len(w) >= 4 else 0.0
    if en >= 2.0 and en >= fl - 0.2 and not (in_root and en < 3.2):
        strength = min(1.0, (en - 1.5) / 2.5)
        p = {"ceb": .05, "fil": .05, "eng": .05 + .9 * strength}
        if ceb_ev and en < 3.6:
            p["ceb"] += .35 * ceb_ev
        return _norm(p), "corpus"
    if _agglutinated_english(w):
        return {"ceb": .42, "fil": .42, "eng": .16 + 0.0}, "affix"  # prefix is C/F, stem is English: see below
    fil_ev = max(0.0, min(1.0, (fl - 2.0) / 2.5)) if fl > en + 0.5 else 0.0
    if ceb_ev or fil_ev:
        p = {"ceb": .04 + .86 * ceb_ev, "fil": .04 + .86 * fil_ev, "eng": .04}
        if ceb_ev and fil_ev:  # root exists in both: let context decide
            p["ceb"], p["fil"] = .45, .45
        return _norm(p), "corpus"
    post = _nb_post(w)
    if post and len(w) >= 4:
        top = max(post.values())
        if top >= 0.55:
            return {l: .12 + .76 * post[l] for l in LANGS}, "guess"
    return None, "none"


def _norm(p):
    s = sum(p.values())
    return {k: v / s for k, v in p.items()}


# ---- 4. context smoothing ----------------------------------------------------------------------------
STRONG = 0.8
WINDOW = 10


def resolve(emits, prior=None):
    """Pick a language for every position.
    Words with strong evidence keep their own label. Weak or shared words (ang, sa, na, ako, ...) are weighed
    against the Bisaya/Filipino words around them (up to WINDOW words each side, nearer words count more);
    with no neighbours the session prior decides, and Bisaya is the default for this pilot."""
    n = len(emits)
    strong: list[str | None] = [None] * n
    for i, e in enumerate(emits):
        if e and max(e.values()) >= STRONG:
            strong[i] = max(e, key=lambda k: e[k])
    prior = prior or {"ceb": .5, "fil": .3, "eng": .2}
    out = []
    for i, e in enumerate(emits):
        if e is None:
            out.append(None)
            continue
        if strong[i]:
            out.append(strong[i])
            continue
        votes = {"ceb": 0.0, "fil": 0.0}
        for j in range(max(0, i - WINDOW), min(n, i + WINDOW + 1)):
            sj = strong[j]
            if j != i and sj in votes:
                votes[sj] += 1 / (1 + abs(i - j))
        tot = votes["ceb"] + votes["fil"]
        ctx = {l: (votes[l] / tot if tot else prior[l] / (prior["ceb"] + prior["fil"])) if l in votes else 1.0
               for l in LANGS}
        sc = {l: e[l] * (0.35 + ctx[l]) for l in LANGS}
        out.append(max(sc, key=lambda k: sc[k]))
    return out


def analyze(text, prior=None, use_guess=True, context=True):
    """Label each word. Returns list of dicts {word, lang|None, kind}."""
    toks = TOKEN.findall(text)
    ems, kinds = [], []
    for t in toks:
        e, k = emission(t)
        if k == "guess" and not use_guess:
            e, k = None, "none"
        ems.append(e)
        kinds.append(k)
    if context:
        path = resolve(ems, prior)
    else:
        path = [max(e, key=e.get) if e else None for e in ems]
    out = []
    for t, e, k, l in zip(toks, ems, kinds, path):
        if e is None:
            out.append({"word": t, "lang": None, "kind": "none"})
        elif k == "affix" and _split_hyphen(t.lower()) is None:
            out.append({"word": t, "lang": "eng", "kind": k})  # nagrepeat: the content word is English
        else:
            out.append({"word": t, "lang": l, "kind": k})
    return out


def doc_prior(texts):
    """Session-level prior for ceb vs fil from exclusive markers (so ambiguous words follow the class's language)."""
    c = Counter()
    for t in texts:
        for tok in TOKEN.findall(t.lower()):
            if tok in CEB:
                c["ceb"] += 1
            elif tok in FIL:
                c["fil"] += 1
            elif tok in ENG_FUNC:
                c["eng"] += 1
    tot = sum(c.values())
    if tot < 8:
        return None
    return {l: (c[l] + 2) / (tot + 6) for l in LANGS}


def summarize(labelled):
    """Counts and percentages over classified words. Unclassified words are reported separately."""
    c = Counter(x["lang"] for x in labelled if x["lang"])
    n = sum(c.values())
    total = len(labelled)
    pct = {l: round(100 * c[l] / n, 1) if n else 0.0 for l in LANGS}
    return {"counts": {l: c[l] for l in LANGS}, "percent": pct, "classified": n, "total": total,
            "coverage": round(100 * n / total, 1) if total else 0.0,
            "guessed": sum(1 for x in labelled if x["kind"] == "guess")}


def tag_string(summary):
    """Compact value for TranscriptSegment.language_tags, e.g. 'ceb:62,eng:30,fil:8'."""
    p = summary["percent"]
    return ",".join(f"{l}:{int(round(p[l]))}" for l in sorted(LANGS, key=lambda x: -p[x]) if p[l] >= 1)
