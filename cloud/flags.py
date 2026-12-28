"""بيعلّم على الكلام اللي محتاج مراجعة. بيدوّر على كلمات، مش بيفهم معنى: القرار لصاحبة الأغنية"""
import re

WHY = dict(w="ستات وغزل", i="شتيمة", h="مخالف للشرع")
PRE = r"(?:[وف])?(?:ع)?(?:[بلك])?(?:ال|لل)?"
SUF = r"(?:ي|ني|ك|كي|كو|كم|ه|ها|هم|هن|نا|ين|ات|تي|تك|تها|ته|اتي|اتك|يني|وا|و|ت|تو)?"
VERB = r"(?:[وف])?(?:ه|ح|ب|م)?(?:ا|ي|ت|ن)?"
STEMS = dict(  # every stem is written the way norm() leaves it: no hamza, no taa marbuta, no alef maqsura
    w=dict(noun="بنت|بنات|بنوته|بنوتي|ست|ستات|ستو|نسوان|نساء|حريم|مره|حبيب|حبيبه|حبيبت|حب|هوي|غرام|عشق|عشيق|عشيقه|غزل|مزه|مزز|موزه|موزز|صاروخ|عروسه|عروست|شفايف|شفايفها|خدود|خصر|وسطها|قمر|ليلي|حلوه|حلوين|جميله|فتنه|دلوعه|دلع|حضن|احضان|بوسه|بوس|قلبها|عيونها|عينيها|عنيها|جمالها|جسمها|رقتها|انوثه|صاحبتك|صاحبته|مضيفه|فستان|تاتو|darling|honey|boobs|women|woman|girl|girls|baby|babe|lady|love|sexy|kiss",
           verb="حب|حبه|عشق|بوس|حضن|غازل|عاكس|دلع|واعد"),
    i=dict(noun="كلب|كلاب|حمار|حمير|خنزير|خنازير|زباله|وسخ|وسخه|واطي|حقير|سافل|سفله|غبي|اغبيا|عبيط|متخلف|متخلفين|حيوان|خول|خولات|معرص|معرصين|عرص|متناك|شرموط|شرموطه|شرموطين|شراميط|قحبه|قواد|زاني|احا|اهبل|هبل|معفن|معفنين|نتن|جبان|خرا|زفت|خسيس|اهطل|بغل|برص|خرفان|عاهره|عواهر|عاهرات|طيز|كس|زب|لبوه|fuck|fucking|fucked|shit|bitch|bitches|ass|motherfucker|nigga|niggas",
           verb="لعن|شتم|نيك|عرص"),
    h=dict(noun="خمر|خمره|خمور|بيره|ويسكي|فودكا|شمبانيا|نبيذ|تيكيلا|سكران|سكرانين|سكاري|كاس|كاسات|حشيش|حشيشه|جوينت|جوينتات|بانجو|سيجاره|سجاير|سيجار|شيشه|دخان|مخدرات|كوكايين|هيروين|بودره|ترامادول|برشام|حبوب|استروكس|شابو|افيون|مسطول|مساطيل|مبرشم|قمار|بوكر|كازينو|رقص|رقاصه|رقاصات|ديسكو|زنا|حرام|سحر|ساحر|عفريت|عفاريت|شيطان|شياطين|ابليس|صنم|كفر|كافر|ربا|سلاح|مطوه|مطاوي|عربيد|زار|جن|افيونه|cocaine|coke|weed|hash|hashish|drunk|vodka|whiskey|henny|wine|beer|joint|smoke|smoking|high|casino|club|devil|demon|voodoo|drugs|xanax|codeine",
           verb="سكر|حشش|رقص|دخن|شرب|سرق|قتل"),
)
PHRASES = dict(w=["يا قمر", "يا جميل", "يا حلو"], i=["ابن ال", "بنت ال", "ولاد ال", "كس ام", "دين ام", "روح ام", "يلعن", "ينعل", "يا ابن"], h=["والنبي", "وحياتك", "وحيات", "وغلاوه", "اعبدك", "بعبدك", "يا ربي عليك"])
HER = re.compile(r"(?:[وف])?(?:انتي|اليكي|(?:و)?(?:علي|لي|في|بي|معا|ويا|عندي|منا|جمبي|جنبي|عين|عيون|عنيي|قلب|شفت|حبي|بحب|سيبت|قولت|كلمت)كي)$")
LET = {"جنه", "الجنه", "جنتي", "مزاجنجي", "كيفك", "كيفكم", "حبه", "باري", "بارك", "كافي", "ستين", "سته", "عبدالله", "عبد", "حبوبه", "شربات", "اللف", "لفه", "هواي", "مره", "ست"}
MARKS = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u0640]")


def norm(s):
    s = MARKS.sub("", s.lower())
    return s.translate(str.maketrans("أإآٱىةؤئڤ", "اااايهويف"))


RX = {k: re.compile(rf"(?:{PRE}(?:{v['noun']}){SUF}|{VERB}(?:{v['verb']}){SUF})") for k, v in STEMS.items()}
WORD = re.compile(r"[\w\u0610-\u061a\u064b-\u065f\u0670]+")


def mark(line):
    """[(from, to, why)] over the line as it is written"""
    out = []; words = [(m.start(), m.end(), norm(m.group())) for m in WORD.finditer(line)]
    for a, b, w in words:
        if w in LET: continue
        k = next((k for k in "ihw" if RX[k].fullmatch(w)), None) or ("w" if HER.fullmatch(w) else None)
        if k: out.append((a, b, k))
    joined, at = "", []
    for a, b, w in words: at.append((len(joined), a, b)); joined += w + " "
    for k, ps in PHRASES.items():
        for p in ps:
            i = (" " + joined).find(" " + p)
            while i >= 0:
                j = i + len(p); hit = [(a, b) for s, a, b in at if s < j and s + (b - a) > i]
                if hit: out.append((hit[0][0], hit[-1][1], k))
                i = (" " + joined).find(" " + p, i + 1)
    clean, end = [], -1
    for a, b, k in sorted(out, key=lambda x: (x[0], -x[1])):
        if a >= end: clean.append((a, b, k)); end = b
    return clean
