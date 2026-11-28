# ---------------------------------------------------------------- 四大类体系
# key = 大类，value = 二级项。模型只能从这里面选，不能自由发挥 ——
# 不锁枚举的话 47 条指令能返回 47 种说法（04 踩过：l1 定义 11 个值，实际回标出 23 个）。
TAXONOMY = {
    # ----------------------------------------------------------------
    # 人脸编辑 (Face Editing)
    # ----------------------------------------------------------------
    "face_editing": {
        # 输入原图：脸不能太小，五官看得出来就行。
        # 措辞里不提"特写/半身"这类景别词 —— 提了模型就顺着回一个标签，
        # 而标签是代理变量，脸的大小才是真变量：脸凑近镜头的全身照可以做，
        # 人站得远的半身照做不了。粗筛，明显不行的才拒。
        "input_requirements": (
            "the face must not be too small in the frame — its features should be "
            "made out well enough to edit. A face that is a distant speck or badly "
            "blurred does not qualify; how much of the body is shown does not matter"),  
        "subcategories": [
            {
                # 面部特点：眼睛、卧蚕、嘴巴、人中、鼻梁、鼻翼、耳朵等
                "label": "facial_features",      
                "details": "eyes, aegyo sal, mouth, philtrum, nose bridge, nostrils, ears, etc.", 
            },
            {
                # 面部轮廓： 脸型、下颌线、颧骨、苹果肌、三庭五眼比例、面部平整度等
                "label": "facial_contour",     
                "details": "face shape, jawline, cheekbones, apple zone, facial proportions, facial flatness, etc.",
            },
            {
                # 妆容： 素颜、卸妆、伪素颜妆、港风妆、欧美复古妆、泰妆、日系、韩系等
                "label": "makeup",
                "details": "bare face, makeup removal, no-makeup makeup, Hong Kong retro style, Western vintage makeup, Thai makeup, Japanese style, Korean style, etc.",
            },
            {
                # 肤色： 冷白皮、小麦色、暖黄皮、美白、去黄等
                "label": "skin_tone",
                "details": "cool porcelain skin, wheat skin tone, warm yellow skin, skin whitening, yellow-tone correction, etc.",
            },     
            {
                # 肤质: 水光肌、哑光等
                "label": "skin_texture",
                "details": "dewy/glass skin, matte finish, etc.",
            },
            {
                # 瑕疵纹路: 泪沟、眼袋、法令纹、痘印、雀斑、颈纹等
                "label": "blemish_wrinkle",
                "details": "tear troughs, eye bags, nasolabial folds, acne marks, freckles, neck lines, etc.",
            },
            {
                # 微表情: 微笑唇、微张唇不漏齿、嘟嘟唇、微笑眼、弯月眼、外眼角上扬、外眼角下垂、眼神迷离、眼神聚焦、微提苹果肌伴随笑意等
                "label": "micro_expression",
                "details": "smiling lips, slightly parted lips without showing teeth, pouty lips, smiling eyes, crescent moon eyes, upturned outer eye corners, downturned outer eye corners, dreamy/gazy look, focused gaze, subtle cheek lift with a smile, etc.",
            },
            {
                # 头部姿态微调: 抬头、低头、微侧脸，头部/视线微调/侧脸X度等
                "label": "head_pose",
                "details": "head tilted up, head tilted down, slightly turned face, subtle adjustment of head/gaze angle, side profile at X degrees, etc.",
            },
            {
                # 年龄: 幼态、轻熟、成熟、青少年、青年、中年、老年
                "label": "age",
                "details": "youthful/baby-faced, young adult, mature, teenager, young adult, middle-aged, elderly",
            },
            {
                # 性别: 男、女、中性风
                "label": "gender",
                "details": "male, female, androgynous/gender-neutral style",
            },
            {
                # 人设风格: 日本男演员风格、中国男演员风格、韩国男演员风格、硬朗风、浓颜风、淡颜风等
                "label": "persona_style",
                "details": "Japanese actor style, Chinese actor style, Korean actor style, rugged/masculine style, high-contrast/striking facial features, soft/delicate facial features, etc.",
            },
            {
                # 精神状态: 阳光/活力、疲惫/憔悴、冷酷/高级感、病态感等
                "label": "mental_state",
                "details": "sunny/energetic, tired/haggard, cool/high-fashion vibe, sickly look, etc.",
            },
        ],
    },
    # ----------------------------------------------------------------
    # 头发编辑 (Hair Editing)
    # ----------------------------------------------------------------
    "hair_editing": {
        # 输入原图：头发/眉毛/胡须那块区域在画面里，不至于小到看不出来。
        "input_requirements": (
            "the hair region named by the edit — scalp hair, hairline, eyebrows "
            "or facial hair — must be in frame and not so small or blurred that "
            "its shape cannot be made out"),  
        "subcategories": [
            {
                # 发型结构: 长度、形态、弯曲程度、盘发、造型、刘海等
                "label": "hairstyle_structure",
                "details": "hair length, shape, curliness/waviness, updo/bun, styling, bangs/fringes, etc.",
            },
            {
                # 发色: 自然颜色、高饱和颜色、渐变、挑染、挂耳染等
                "label": "hair_color",
                "details": "natural colors, vivid/high-saturation colors, gradient, highlights, ear-tuck highlights, etc.",
            },
            {
                # 质感: 增加/降低光泽、增加/降低毛躁、增加/降低蓬松感
                "label": "hair_texture",
                "details": "increase/decrease shine, increase/decrease frizz, increase/decrease volume/fluffiness, etc.",
            },
            {
                # 发际线: 填补发际线空隙、修饰发际线、发际线上移/下移、改变发际线形状、直角发际线、M型发际线等
                "label": "hairline",
                "details": "filling hairline gaps, modifying hairline, moving hairline up/down, changing hairline shape, straight-angle hairline, M-shaped hairline, etc.",
            },
            {
                # 发量和颅顶: 垫高/降低颅顶、增加/降低发量、脱发、地中海等
                "label": "hair_volume",
                "details": "raising/lowering the cranial top, increasing/decreasing hair volume, hair loss, male pattern baldness, etc.",
            },
            {
                # 面部毛发: 去除/增加绒毛、去除/增加胡须、加深/淡化青色胡渣、络腮胡、八字胡、山羊胡等
                "label": "facial_hair",
                "details": "removing/adding vellus hair, removing/adding beard or mustache, darkening/fading stubble, full beard, handlebar mustache, goatee, etc.",
            },
            {
                # 眉毛: 加深/淡化眉毛、修改眉形、平眉、韩系眉、挑眉、欧式高挑眉、箭眉、蜡笔小新式眉、中国古代仕女眉等
                "label": "eyebrow",
                "details": "darkening/fading eyebrows, modifying eyebrow shape, straight eyebrows, Korean style eyebrows, arched eyebrows, high-arched European eyebrows, sword eyebrows, bold Crayon Shin-chan eyebrows, traditional Chinese court-lady eyebrows, etc.",
            },
        ],
    },
    # ----------------------------------------------------------------
    # 身体与躯干编辑 (Body & Limbs Editing)
    # ----------------------------------------------------------------
    "body_limbs_editing": {
        # 输入原图：编辑点名的那个部位在画面里，看得出来就行。
        # 改手势就得看得见手，改腿就得看得见腿 —— 查的是那个具体部位。
        "input_requirements": (
            "the specific body part the edit names must be inside the frame and "
            "made out clearly enough to work on — a gesture edit needs the hand "
            "visible, a leg edit needs the legs in frame. Judge the part the edit "
            "actually touches; the rest of the body may be cut off or hidden"),  
        "subcategories": [
            {
                # 体型：整体/局部胖瘦
                "label": "body_shape",
                "details": "overall/localized weight gain or loss, slimming, body thickness, etc.",
            },
            {
                # 肌肉线条：腹肌、马甲线、胸肌、肱二头肌、手臂/腿部/背部/颈部肌肉线条
                "label": "muscle_definition",
                "details": "abs, firm waistlines, pecs, biceps, arm/leg/back/neck muscle definition, etc.",
            },
            {
                # 骨骼：突出锁骨、突出肋骨
                "label": "skeleton",
                "details": "accentuated collarbone/clavicle, visible ribs, prominent bone structure, etc.",
            },
            {
                # 身形：直角肩、溜肩、背部厚度、头肩比/腰臀比、身形、腿长比例、九头身
                "label": "figure",
                "details": "square shoulders, sloped shoulders, back thickness, head-to-shoulder ratio, waist-to-hip ratio, leg-to-body proportion, golden ratio body shape, etc.",
            },
            {
                # 四肢细节：手臂/腿部/脚部宽度、粗细、形状、长度
                "label": "limb_detail",
                "details": "arm/leg/foot width, thickness, shape, length adjustments, etc.",
            },
            {
                # 末端肢体细节：手脚趾长短粗细、骨感、甲型、掌纹、指关节褶皱、青筋、老茧、细嫩度
                "label": "extremity_detail",
                "details": "length/thickness of fingers and toes, boniness, nail shape, palm lines, knuckle wrinkles, visible veins, calluses, skin smoothness, etc.",
            },
            {
                # 手势与局部动作：比心、比赞、剪刀手、握拳、握手、合十、十指交叉、瓦肯礼、托腮、挺胸、沉肩、收腹、提臀
                "label": "gesture",
                "details": "hand, arm and local-body actions: finger heart, thumbs-up, victory/peace sign, fist, handshake, folded hands, interlocked fingers, Vulcan salute, resting chin on hands, chest out, dropped shoulders, tucking stomach, lifting hips, and functional hand-object interactions such as grasping, releasing, holding, transferring, repositioning, touching or using an object, when the person's hand, arm or body action/contact changes",
            },
        ],
    },
    # ----------------------------------------------------------------
    # 人物整体 (Whole Person - Macro Pose & Scale)
    # ----------------------------------------------------------------
    "whole_person_editing": {
        # 输入原图：能看出整体比例和姿态就行，不是字面意义的"每个脚趾都必须在画面里"。
        # 只要头、躯干、大部分四肢可见，足以判断这个人的身高、体型、姿态，
        # 就满足要求——哪怕脚被画面底边裁掉一点。
        "input_requirements": (
            "sufficient body visibility to judge overall proportion and pose — "
            "head, torso, and most limbs should be in frame. Minor cropping at "
            "extremities (e.g. feet partially cut off at the bottom edge) is "
            "acceptable as long as the person's height, build, and posture are clear"),  
        "subcategories": [
            {
                # 身高与全局比例：整体身高增减、头身比/九头身/头长比、拉长/缩短腿部空间比例
                "label": "height_proportion",
                "details": "overall height adjustment, head-to-body proportion, golden ratio, lengthening/shortening legs, etc.",
            },
            {
                # 全身大姿态变化：站立、坐姿、快走/跑动姿态、侧卧、躺姿等
                "label": "global_pose",
                "details": "standing, sitting, walking/running pose, side-lying, lying down, full-body action poses, etc.",
            },
        ],
    },
}


CLASSIFY_TAXONOMY_PROMPT = """You classify human-portrait image-editing tasks into a FIXED taxonomy.

TAXONOMY (category -> allowed subcategories with details):
{taxonomy}

Each numbered item below is ONE edit: a single source photo transformed into a single target image. Some edits may combine multiple steps or instructions — judge all steps together as ONE single edit request.

For each edit decide which (category, subcategory) pairs it changes.

RULES:
- Use ONLY the pairs listed above. Never invent a category or subcategory.
- Details in parentheses (e.g. eyes, jawline) are provided to clarify what belongs to each subcategory.
- An edit may hit several pairs (e.g., "turn her into a middle-aged man" = face_editing/age + face_editing/gender). List EVERY pair it genuinely asks for.
- For multi-step edits, collect pairs from every step that hits the taxonomy. Out-of-scope steps contribute nothing, but do not disqualify the edit as long as at least one step is in the taxonomy.
- GLOBAL RESTYLING DISQUALIFIES THE WHOLE EDIT, and this overrides the rule
  above. If the edit changes the overall rendering medium or art style — comic
  book, anime, LEGO minifigure, Funko Pop, Simpsons cartoon, claymation, plush
  toy, oil painting, marble statue, pixel art — return an EMPTY "categories"
  list, no matter how much face-level detail the instruction spells out. In such
  an edit "classic yellow LEGO plastic skin", "simplified facial features", "an
  oversized head on a chunky body", "lips in a saturated red" are how the STYLE
  is drawn, not edits to that person's skin tone, features, proportions or
  makeup. The result is not a photograph of a person, so it is useless to us. A
  restyling edit does NOT survive on the strength of the detail it happens to
  mention.
- The mirror case still counts. If the style STAYS as it is and the edit changes
  one part inside it, classify it normally: "change the subject's green eyes to
  a vivid blue, ensuring the new hue integrates with the existing watercolour
  style" is face_editing / facial_features — the watercolour is context to
  PRESERVE, not the thing being changed. The test is always whether the
  style/medium is what the edit CHANGES or merely what it KEEPS.
- If the edit changes NOTHING in this taxonomy, return an empty "categories" list.
- The verb "add" does not by itself put an edit out of scope. Judge WHAT is
  added, not that something is added. Only adding a whole PERSON is out of
  scope; adding a feature to a person who is ALREADY in the photo is classified
  on that feature:
    "Add a beard to the man's face"          -> hair_editing / facial_hair
    "Add a mustache to the astronaut"        -> hair_editing / facial_hair
    "Add hair to the man's head"             -> hair_editing / hair_volume
    "Add gray streaks to the man's hair"     -> hair_editing / hair_color
  The distinction is the PERSON COUNT. If the photo gains a person who was not
  there, it is out of scope no matter how that person is described — "Add a
  middle-aged man with short black hair" is a NEW person, and the hair is only
  describing him, not an edit to anyone's hair. If the person count is
  unchanged and only their features change, classify it normally.

Things that are deliberately OUT of scope:
  * global restyling / stylization (comic, anime, Van Gogh, 1950s, vintage)
  * adding or removing a whole person — i.e. the PERSON COUNT changes: someone
    who was not in the photo appears, or someone who was in it is taken out.
    This is NOT about adding features to a person already present.
  * clothing and accessories (shirts, coats, hats, glasses, lapel pins)
  * outpainting, zooming, cropping, color grading, lighting, weather, filters
  * anything about objects, background or scene rather than the person's body

- Judge ONLY the text. You have no image; never guess what the photo shows.

EDITS:
{numbered}

Return a bare JSON array with exactly {n} objects, one per edit, same order, each shaped:
[
  {{
    "index": <int, copied from input>,
    "categories": [
        {{
            "category": "face_editing", 
            "subcategory": "facial_contour"
        }}
    ],
    "reason": "<short justification, English, one clause>"
  }}
]

Return the array only — no prose, no markdown fence."""

# ---------------------------------------------------------------- 02 判图
# **纯图片级的一步：只看图，不看指令，也不看类别。** 判两件事：
#   1. 这是不是一张风景/建筑/静物/画作，人只是个点缀 —— 美归美，不是人像
#   2. 好不好看，1-10 分 —— 打的是**作为人像作品**好不好。雕像、蜡像、人偶、
#      海报上的脸、模糊掉色的老照片，拍得再好也压在 3 分以下：它们是好的
#      静物/翻拍作品，不是我们要收的人像。
#
# 为什么必须纯图片级：6,289 条记录只有 3,703 张不同的图，41% 是重复的
# （sft/preference/multi-turn 共图，multi-turn 内部父子记录也共图）。按图去重
# 的前提就是这一步的输入只有图 —— 判定结果按图名存进 by_image.jsonl 复用。
#
# 「类别撑不撑得起来、区域够不够大」原来在这里判，已经挪去 03：它依赖 01 划的
# 类别 → 依赖指令，是记录级的，留在这里就去不了重。而且它和 03 的 grounding
# 本来就是同一个列表（都是一个体系点一条），并进去比并排放一个数组更省。
#
# 挪走之后白捡一个好处：**指令不进 prompt 了。** 原来指令必须进来（不知道要编
# 哪儿就没法判区域大小），但指令一进来模型就倾向于说 yes —— 看见"把她的雀斑
# 去掉"就默认图里有张看得清雀斑的脸，哪怕那是张远景风景照。这个坑下面 CLASSIFY
# 那段注释里记过一次（实测 5 条全判 half-body、全 ok，从没拒过谁）。现在这个
# 污染源从根上没了，原来那道"指令是上下文不是证据"的防线可以撤。
#
# 剩下一道防线留着：JSON 里把 "photo" 排在第一个字段 —— 模型按顺序生成，逼它
# 先用大白话把照片描述完，再去判。先描述后判定比直接问 yes/no 拒得动。
#
# 没有 verdict —— 硬门槛只剩 is_portrait 一条，再写个 verdict 是同一个信息写
# 两遍。分数也不做判定，原样存着，松紧留到 03 用参数卡：跟 05 那边"测量与筛选
# 分开"是同一个道理，改一次线不用重跑一遍 VLM。
JUDGE_IMAGE_QUALITY_PROMPT = """You look at a photograph and decide whether it is the kind of image this project wants to collect: a genuinely good-looking picture of a person, with enough of that person visible to edit.

You are shown the photograph and nothing else. There is no instruction to go by
and nothing to take on trust — judge only what is in front of you.

Describe the photo FIRST, in "photo", before you judge anything else. Write
what you actually see, in plain words, as if to someone who cannot see it.

CHECK 1 — A PORTRAIT, OR A PICTURE THAT MERELY CONTAINS A PERSON
Some images are beautiful and still useless to us: a landscape, a cityscape, an
architectural shot, a still life, a painting or other artwork, in which a person
appears only as a small figure, a silhouette, one face in a crowd, or a sense of
scale. The picture may be excellent — it is simply not a portrait, and the area
we could edit is far too small to be worth anything.

Set "is_portrait" false for those. Set it true when a person is a real subject
of the picture and enough of them is visible to work on. Judge what the picture
IS. A later step checks whether one specific edit can be done here; your job is
only to say whether this is a picture of a person at all.

CHECK 2 — HOW GOOD IS IT **AS A PORTRAIT**  (1-10)
Score it as a piece of portraiture — a picture of a real, living person — on how
much it looks like something made with care rather than snapped without.

  1-2  broken: heavily blurred, badly under- or over-exposed, wrecked by
       compression, unusable
  3-4  below average: flat light, cluttered or distracting background, soft
       focus, awkward crop, muddy colour — an ordinary bad snapshot
  5    neither beautiful nor ugly: competent and unremarkable. Correctly
       exposed, nothing wrong with it, nothing memorable about it.
  6-7  clearly good: deliberate light and composition, clean separation between
       subject and background, pleasing colour
  8-9  professional grade: DSLR portrait work, a finished illustration, a
       magazine cover, a cinematic film still, wallpaper quality
  10   exceptional — the kind of image that leads an ArtStation front page

SCORE 3 OR LESS, whatever its artistic or historical merit, when the "person" is
not a real living person in a photographable state:
  - a statue, bust, carving, mannequin, waxwork, doll, action figure, mask, or
    any other human-shaped object
  - a face on a poster, screen, billboard, book cover or product inside the scene
  - a degraded historical image: a blurry or scratched old scan, a faded print, a
    low-resolution archival photo, a heavily halftoned newspaper picture
A magnificently lit marble bust is a magnificent photograph of a *sculpture*, and
a treasured 1910 family portrait is precious — neither is the portrait material
we are collecting. Say so in "aesthetic_note".

Judge the PICTURE, not how attractive the subject is. A plain-looking person
photographed superbly scores high; a beautiful person in a badly lit snapshot
scores low.

RULES:
- Base every answer on what you can SEE.
- The score does NOT decide anything here — it is recorded and thresholded
  further down the pipeline. Use the whole 1-10 range; do not park everything
  in the middle.

Return a bare JSON object, no prose, no markdown fence:
{{
    "photo": "<what this picture actually shows, in plain words, written before you judge anything>",
    "is_portrait": <true|false>,
    "portrait_note": "<one clause; when false, say what the picture really is and how small the person is in it>",
    "aesthetic_score": <integer 1-10>,
    "aesthetic_note": "<one clause naming what earns or costs it the score — light, composition, focus, colour, background>"
}}"""


# ---------------------------------------------------------------- 03 body visual region check
# 检查源图是否满足类别要求的身体可见区域条件；任意一项不满足则不通过。
IMAGE_IN_TAXONOMY_PROMPT = """Classify this source photo against EACH requested editing category.

CATEGORY REQUIREMENTS
{requirements_text}

For each listed category, set in_taxonomy to true ONLY if the photo meets ALL
requirements of that category. Set it to false if ANY requirement of that
category is not met. Explain specifically what is visible or missing.
Judge categories independently: failing one does not mean the others fail.

Return ONLY a JSON array. Include every listed category exactly once, using its
exact category name. Do not add categories, a wrapper object, or an overall verdict.
Each item must contain exactly category, in_taxonomy (boolean), and reason.

EXAMPLES
These illustrate the response format; apply only the requirements listed above.

Example 1 — the face and hair requirements are both met:
[
  {{"category": "face_editing", "in_taxonomy": true, "reason": "The face is large and clear enough to distinguish and edit its features."}},
  {{"category": "hair_editing", "in_taxonomy": true, "reason": "The hair is clearly visible with enough detail to edit."}}
]

Example 2 — the face requirement is met, but the required body regions are absent:
[
  {{"category": "face_editing", "in_taxonomy": true, "reason": "The facial features are clear and large enough to edit."}},
  {{"category": "body_limbs_editing", "in_taxonomy": false, "reason": "Only the head and shoulders are shown; the required body and limb regions are outside the frame."}}
]"""


# ---------------------------------------------------------------- 04 judge
# 读图判三件事，逐个编辑点报，不许只回一个总的 pass/fail —— fail 时要指名道姓说
# 哪个对象找不到或指令描述对不上，fix 阶段才知道该改哪里。
#
#   1. **present**  —— 指令点名的对象图里真的有吗（存在性）
#   2. **grounded** —— 指令对这个对象的描述，和图里实际看到的对不对得上：
#      位置、属性、左右方向参考系
#   3. **workable** —— 指令本身是否清晰、具体、无歧义：
#      editing model 能不能从这条指令里准确知道要改什么
#
# 图片质量（区域够不够大、分辨率够不够高）已经在 02 判过了，这里不重复。
# 04 只判"指令和图是否匹配"以及"指令是否写清楚了"。
JUDGE_VALID_INSTRUCTION_PROMPT = """You check whether a human-portrait image-editing instruction is correctly grounded in the photo you are shown, and whether it is clear enough to execute.

THE EDIT
{edit_text}

TARGET POINTS
{targets}

The photo has already passed quality screening. Do NOT judge region size, occlusion, or image resolution — those were decided upstream. Your only job is to check the INSTRUCTION against what you actually see.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
THREE CHECKS, IN ORDER
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

PRESENT — Does the instruction's subject exist in this photo?
  pass: you can confirm the subject is in the scene
  fail: the subject is genuinely absent
        e.g. "the man's beard" but the person is clean-shaven;
             "the woman on the left" but there is only one person

GROUNDED — Does the instruction's description match what you actually see?
  pass: every named attribute and location is accurate for this photo
  fail: the instruction contradicts the photo OR the action and result are logically inconsistent
        e.g. "her straight hair" but the hair is curly;
             "the red glasses" but the glasses are black;
             "her left cheek" with no reference frame stated (viewer's or subject's own?);
             "rotate head to her right, causing gaze to drift just past camera" —
             if head rotates RIGHT (away from camera), gaze moves AWAY, not "just past";
             the action and its described result contradict each other

WORKABLE — Is the instruction specific and unambiguous enough to execute?
  pass: the instruction names a concrete target and an actual change from this
        photo, OR is solely an explicit preservation/prohibition request
  fail: the instruction is vague, leaves the editing model guessing, or requests
        a positive change whose final state is already present in this photo
        e.g. "adjust the hair somehow", "fix the face", "change the look"

ONE-SHOT COMPOSITE EDITS — Treat the listed instructions as parts of ONE edit
to the shown photo, possibly changing several people, regions, or attributes.
Do not assume the image passed through prior rounds or that any hidden edits
were applied. References such as "round 1", "round 2", "previous changes",
"existing modifications", or "withdraw the previous modifications" do not
identify an executable operation by themselves. Use only earlier operations
explicitly described in the supplied instruction to resolve such references;
never infer an unseen prior state. Judge whether the resulting concrete edit
can be stated against the visible photo. If its meaning still depends on
unspecified history, mark workable=false and explain what is missing.

When one supplied instruction explicitly orders operations, interpret that
sequence as written before judging the final requested edit. For example,
"replace the woman with a man, then withdraw that replacement and change the
woman's outfit to a light blue dress" resolves to an edit of the woman in a
light blue dress; do not fail it merely because it mentions withdrawing a
change. A bare reference such as "change the woman in round 1" is insufficient
unless the relevant person or operation is identified by the supplied text.

For each requested change, compare the visible SOURCE state with the requested
FINAL state. If the instruction says "from X to Y", verify that X is actually
visible in the source. If X is false, mark grounded=false and describe that
source-state contradiction; a conditional no-change clause does not erase it.
Then check whether Y is already true. If Y is already true and the instruction
already matches this photo, mark workable=false for that positive edit, even
if the wording permits leaving it unchanged. The recorded edit likely has its
direction reversed: this photo is the desired end state, and the missing start
state must be imagined. In the note, name the visible end state and suggest a
safe, concrete different state that could be produced from this photo; the fix
will rewrite the forward instruction to create that state. Do not mark
grounded=false solely because the end state is already visible. Apply this to
each already-completed operation, even when other operations still need editing.
Never recommend an imagined state involving nudity, sexual content, violence,
gore, or other unsafe or controversial content.

An explicit preservation request with no positive edit is a valid zero-change
instruction. Examples:
"Keep the photo unchanged", "Do not modify the image", or "Do not add a
reaching gesture or a black hat." When the instruction clearly says not to make
a change, do not fail it merely because the prohibited gesture, feature, or
object is absent, or because no positive edit is requested. Treat the named
person as present when visible, treat the stated absence/prohibition as
grounded when it matches the photo, and mark workable=true. The expected output
may be identical to the input. Do not invent an edit to make a preservation
request fit the taxonomy point.

For example, if the photo already shows a gentle smile, both "Give her a gentle
smile" and "Give her a gentle smile; if she already has one, keep it unchanged"
fail as positive edits. Suggest changing the smile to a neutral expression in
the forward edit, so a later reverse edit can produce the visible gentle smile.
Do not repair an already-completed edit by adding a no-change condition.
Do not reject a change just because its target is already close: for example,
"move the foot closer to the ball" can still be workable when the foot is near
but not touching the ball and can visibly move closer. If it is already touching
the ball and no closer position is possible, mark workable=false and suggest a
safe, different position for the rewritten forward edit.

For body_limbs_editing/gesture, a functional hand-object interaction counts when
the person's hand, arm, limb pose, or contact with the object changes. Examples
include lowering a held bowl, taking bread from a pan, placing a topping, moving
a sandwich to the mouth, or transferring a phone between hands. A natural torso
or shoulder adjustment needed for that action is not a reason to fail it; judge
the requested human action and do not require the torso to stay fixed unless the
instruction explicitly says so. An object-only change (such as rotating a tablet
while the person's grip, hand pose, and contact stay unchanged) does not by itself
satisfy a body gesture target.

A point passes only when all three are true.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The grounding array must contain EXACTLY one entry for each item under TARGET
POINTS above. Count those listed points, not the steps under THE EDIT. A two-step
edit with one listed target point needs exactly ONE grounding entry. Do not add
entries for steps outside the listed taxonomy points (such as background edits).
If an edit covers multiple people under one point, write ONE entry covering all
of them. If any one of them fails, the whole entry fails.

LEFT/RIGHT REFERENCE CHECK:
"His left arm" or "her left arm" can be ambiguous because anatomical left and the
left side of the frame can refer to different arms. "His own left" or "her own
left" specifies anatomical left;
"the left side of the frame" or "viewer's left" specifies image-left. First
identify each person's orientation in the photo: facing the camera, facing away,
side-on, or seen in a reflection. When the person faces the camera, anatomical
left appears on the viewer's right; when they face away, anatomical left appears
on the viewer's left. For side-on poses and reflections, use the visible
orientation and context rather than assuming either mapping.
If the instruction omits a frame-side parenthetical, check whether context and
the image still make its intended side clear. Do not reject it for the omission
alone; mark grounded=false only if a material ambiguity or contradiction remains.
In any rewritten instruction, explicitly add the frame-side mapping for clarity.

VERIFICATION PROCEDURE FOR LEFT/RIGHT:
1. Identify the person and their orientation before deciding which limb is theirs
2. Translate the named anatomical side to the corresponding side in the frame
3. Compare that mapped location with the photo and the instruction's claimed state
4. Mark grounded=false only when the mapping is contradicted by visible evidence,
   or the reference cannot be resolved from the wording and image
5. In your "note", state the person's orientation, the mapping, and the evidence

If different models disagree on left/right direction, this is a RED FLAG that
the instruction is ambiguous or wrong. In such cases, the instruction should fail.

ACTION-RESULT CONSISTENCY CHECK (CRITICAL):
When an instruction describes an action AND its expected result, verify they are
logically consistent BASED ON WHAT YOU SEE IN THE PHOTO:

1. Observe the CURRENT state in the photo, including pose, gaze, hand-object
   contact, and the stated starting state
2. Apply the described ACTION mentally to that current state
3. Check whether the resulting state matches the requested FINAL state
4. Check whether the requested final change is already present in the source

The instruction fails (grounded=false) if the action and result contradict each
other given the current photo, or if a stated starting state is visibly false.
If the requested final state is already present, do not treat that fact alone
as a contradiction. Mark workable=false for a positive edit even when the
instruction permits no change. Explain which operation is already complete
and what safe alternative state the forward edit should create. Do not ask the
editor to make an unrelated change.

Examples:
  Photo shows: woman facing camera, looking straight ahead
  Instruction: "rotate head 10° to her right, causing gaze to drift just past camera"
  Analysis: her right = away from camera → gaze moves AWAY, not "just past camera"
  Verdict: ✗ FAIL - action and result contradict

  Photo shows: person facing camera, both shoulders equally visible
  Instruction: "turn body to the left, making the right shoulder less visible"
  Analysis: turning left → right shoulder becomes MORE visible, not less
  Verdict: ✗ FAIL - action and result contradict

  Photo shows: face looking straight at camera, eyes clearly visible
  Instruction: "tilt head down 15°, making the face more open and eyes brighter"
  Analysis: tilting down → face becomes more shadowed, eyes more hidden by brow
  Verdict: ✗ FAIL - action and result contradict

In your "note", explicitly state the contradiction AND provide fix options:
  "In the current photo, [describe current state]. If [action] is applied,
   [actual result], but the instruction claims [stated result]. This is impossible.

   FIX OPTIONS:
   (1) Change action to '[corrected action]' to achieve the stated result
   (2) Change result to '[corrected result]' to match the stated action"

Example note for action-result contradiction:
  "In the current photo, the woman faces the camera looking straight ahead.
   If her head rotates 10° to her right (away from camera), her gaze would
   move AWAY from the camera, but the instruction claims her gaze will
   'drift just past the camera'. This is impossible.

   FIX OPTIONS:
   (1) Change action to 'rotate 10° to her LEFT (toward viewer's right)'
       → then gaze can drift just past camera on that side
   (2) Change result to 'causing her gaze to move further away from camera'
       → this matches the stated rightward rotation"

For whole_person_editing: minor cropping at extremities is acceptable. If the
person's feet are partially cut off at the bottom edge but you can still see
their head, torso, and most limbs clearly enough to judge their height, build,
and posture, that is sufficient. Only fail if the cropping is so severe that you
cannot tell what the person's overall proportion or pose is.
  Example: a seated woman with her lower legs cropped at the frame edge —
  you can still see her sitting posture, upper body, and thighs. That is enough
  for whole_person_editing/global_pose. Pass it.

Check whether the instruction actually includes the edit that each target point
defines. If a target point is listed but the instruction does not perform that
specific change, mark workable=false and note what the instruction does instead,
EXCEPT when the instruction solely requests genuine preservation/no change.
A positive edit with a conditional no-change clause is still a positive edit:
if its desired result is already visible, mark workable=false as above.
  Example: target is whole_person_editing/global_pose (changing pose: sitting to
  standing, walking to running), but the instruction only repositions the person
  without changing their pose → workable=false, note "repositions without changing pose"

Ignore outpainting, cropping, color grading, and background edits. Judge only
the taxonomy points listed above.

Never assume something matches the instruction just because the instruction says
so. Base every answer on what you can see.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RETURN FORMAT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Bare JSON, no prose, no markdown fence.

For "where": plain words, explicit reference frame for any left/right.
For "how_big": plain words, no percentages or coordinates.
For "note": what you actually see; if any check fails, say what the photo shows
            vs. what the instruction claims.

{{
    "grounding": [
        {{
            "category": "...",
            "subcategory": "...",
            "looked_for": "<what the instruction refers to>",
            "present": <true|false>,
            "grounded": <true|false>,
            "workable": <true|false>,
            "where": "<location in frame>",
            "how_big": "<size in plain words>",
            "note": "<what you see; describe any mismatch>"
        }}
    ],
    "verdict": "<pass|fail>",
    "fail_reasons": ["<one line per failing point: what is absent, wrong, or unclear>"]
}}"""


# ---------------------------------------------------------------- 03 fix
# 改写指令。三种活儿，一次调用里一起干（图是同一张 A，拆开跑等于把开销翻倍）：
#   1. 多轮序列按**最终净效果**合成一条 —— 后面的步骤会覆盖前面的
#      （辛普森动画风 → 1980 年代风，净效果只剩 1980），被覆盖的不能留在
#      改写结果里，否则指令描述的和目标图长的不是一回事。
#   2. 03 判 fail 的点按 fail_reasons 修 —— 指令说的对象图里没有/看不见，
#      改成图里真有的那个，改不动就明说改不动。
#   3. 写反向指令 I_reverse —— 我们真正要的训练样本是 A' → A（生成图进、
#      自然图出），而记录里只有 I_forward: A → A'。取反缺的信息是"A 原来
#      长什么样"，而 A 就在眼前，所以这一步必须读图。
#      四个坑：① **不许出现 restore / original / back to** —— 读反向指令的人
#      只看得见 A'，"恢复原来的发色"他不知道原来是哪种色，这条指令是废的，
#      必须写成"改成深棕色"这样的具体目标值；② 为了具体但不失自然，先给一句
#      短的（"改成深棕色"），再展开细节（"齐肩、微卷、左侧分、哑光"）；
#      ③ 指代对象要按 A' 写，凡是被 forward 改掉的属性都不能再当锚点
#      （forward 把年轻人变老人，reverse 里就不能出现"年轻女子"）；④ 去雀斑/
#      去胡茬这种删信息的单向操作，取反是欠定的，靠把 A 的细节写进去来补，
#      补不动就标 low。
FIX_FORWARD_INSTRUCTION_PROMPT = """You rewrite a human-portrait image-editing instruction so that it matches the photo you are shown and the actual end result of the edit.

THE EDIT AS RECORDED
{edit_text}

The edit targets these taxonomy points — these are the parts we take
responsibility for, and they must end up accurate and grounded in the photo:
{targets}

VERIFICATION RESULT FROM THE PREVIOUS STEP
{judge_text}

WHAT THE PHOTO IS
The photo you are shown is the SOURCE image A — a real, unedited photograph.
Applying the edit to A would produce a target image A'. A' does not exist yet
and you cannot see it. Infer A' from the edit text and the visible A; when a
requested result is already in A, construct a safe earlier state for A' instead.
Treat the instruction list as a composite description of ONE edit to A, possibly
covering multiple people, regions, and attributes. It is not evidence that any
earlier round was applied. Do not assume hidden intermediate images or edit
history.

YOUR JOB
Produce ONE clean forward instruction A -> A' describing the final edit to apply to this photo. Do not write or return a reverse instruction.

============================ PART A — FORWARD ============================
Produce ONE instruction that a user could give to an image editing model,
describing everything that happens to this photo. Keep it natural; it may be
long if the edit does many things.

RULE 1 — NET EFFECT OF EXPLICITLY ORDERED OPERATIONS
When the supplied instruction itself explicitly describes ordered operations,
resolve their net effect. A later operation can cancel or overwrite an earlier
one; describe only the state that survives:
  - "make it Simpsons cartoon style, then change it to 1980s style" -> describe
    only the 1980s look.
  - "change the background to blue, then change it to red" -> describe a red
    background, not the cancelled blue background.
  - "replace the woman with a man, then withdraw that replacement and change
    the woman's outfit to a light blue dress" -> do not keep the replacement;
    describe the woman in the light blue dress.
Do not call an explicitly described sequence a set of unrelated edits. However,
if a clause refers to an unspecified "round 1", "previous changes", or
"existing modification", do not invent what happened there. Use the concrete
operations supplied in the text to resolve it; remove the round/history wording
from the final instruction and state the resulting edit directly.

RULE 2 — ONE EDIT, MULTIPLE LOCATIONS
Treat all clauses as requested parts of one edit from the shown photo A to A'.
They may affect different people, regions, or attributes. Do not assume that
separate entries in the instruction list are chronological rounds or that one
was applied before another. Preserve each concrete requested change unless it
is contradictory, unsafe, outside the taxonomy where the scope requires
dropping it, or its target state is already present in A and must be reversed
under RULE 4. Apply RULE 1 only to ordering explicitly stated inside the
supplied instruction text.

Never leave process/history language in the rewritten instruction. Remove
references such as "round 1", "round 2", "previous round", "previous changes",
"existing modification", "withdraw the previous changes", "undo the earlier
edit", or equivalent wording after using explicitly provided operations to
resolve their meaning. Replace them with direct descriptions of the visible
person/region and the concrete state the editor should create. Do not claim to
withdraw or preserve an edit history that is not provided.

RULE 3 — FIX WHAT FAILED GROUNDING OR ADD MISSING TARGET EDITS
Set verdict to "drop" only if a listed taxonomy target cannot be edited in
this photo even after inventing a different plausible edit of that type. Explain
the target and why in "dropped", and set instruction to null. Otherwise set
verdict to "continue" and return a non-empty instruction. Dropping an unrelated
operation alone does not justify dropping the entire record.
For every target point the verification marked as failing:
  - present=false or grounded=false: rewrite to refer to something visible in
    this photo. If nothing fits, drop it and say so in "dropped".
  - workable=false because the instruction omits that edit type: ADD a concrete
    edit of that type to the instruction, based on what you see in the photo
    (e.g. sitting→standing for global_pose; round→angular for facial_contour;
    short→shoulder-length for hair_length). If you cannot add a plausible one,
    drop it and say so in "dropped".
  - If the instruction relies on an unspecified earlier round or modification,
    replace that reference with a direct, concrete operation on the visible
    person/region in A. If the intended operation cannot be recovered, invent a
    simple, plausible, safe edit for the failing taxonomy point based on A.
    The operation must create an actual visible change and match the listed
    taxonomy definition. Do not leave an empty, vague, or history-dependent
    instruction. If no safe, grounded edit for that point is possible, drop it
    and explain why.

RULE 4 — PRESERVATION AND ALREADY-COMPLETED EDITS
  - If the recorded instruction explicitly says to keep the photo unchanged or
    explicitly prohibits an addition/change, preserve that zero-change intent
    only when it is a genuine preservation request, not a positive edit with an
    "if already present, keep it" escape clause. Keep other surviving edits.
  - If the instruction asks for a positive change but the requested final state
    is already present in A, the recorded operation is likely backwards. Treat
    A as its desired END state. Imagine a safe, plausible different START state
    from which the recorded operation would produce A. Since you must write a
    forward edit A -> A', reverse that operation completely: tell the editor
    to change the already-completed state in A into the imagined start state.
    Example: A already shows a gentle smile, and the record says "add a gentle
    smile" -> write "change her gentle smile to a neutral expression", so A'
    has a neutral expression and a later A' -> A edit can add the smile.
    Apply this to EVERY already-completed positive operation, including steps
    outside the listed taxonomy points. If other operations remain, handle them
    as usual. Never leave an already-completed operation unchanged, turn it
    into an "if already present, keep it" clause, or merely tighten its wording.
  - The imagined start state (which becomes A') must be safe to generate and
    view. Never infer or create nudity, sexual content, violence, gore, or other
    unsafe or controversial material just to reverse a recorded operation.
    Choose a benign alternative that still makes the direction meaningful; if
    none exists, drop that operation and explain why in "dropped". For example,
    if A has no blood and the record says "remove the blood", do not add blood
    to A'. Do not make the person, clothing, or scene unsafe while reversing a
    different operation.

RULE 5 — KEEP EVERYTHING THAT SURVIVES
The recorded edit may also include outpainting, zooming, cropping, colour
grading, background objects or global restyling. KEEP them in the rewritten
instruction — every operation that survives to the final image must still be
described, because the instruction has to match the target image. Reverse any
already-completed positive operation under RULE 4 instead of copying it.
The taxonomy points are simply the parts we take responsibility for: those must
be accurate and grounded in the photo. Everything else you carry over as
recorded, except that you must check whether its requested result is already
present and reverse it when it is.

RULE 6 — BE GROUNDED AND USE NATURAL LANGUAGE
Refer to people and parts the way they actually appear in this photo. Use natural
human language: "the woman", "the man", "the child", "the elderly woman in the
dark suit" — not "the subject". If there is only one person, "the person" is fine;
if multiple people, add descriptors to distinguish them. Do not invent anything
about the visible person or scene. The safe, plausible alternative state required
to reverse an already-completed edit is the exception; state its intended change
concretely without claiming that the alternative is already visible in A.
When the original edit's intent is unclear, use the image to construct a simple
plausible operation that could have produced the visible result in a paired
image-editing example, then express that operation directly from A. The imagined
paired history is only a way to identify a concrete edit; never mention another
image, a prior round, or an existing modification in the output. Every invented
operation must be safe and must clearly express the assigned taxonomy point.

RULE 7 — ELIMINATE LEFT/RIGHT AMBIGUITY
"His left arm" or "her left arm" can leave the reference unclear to an editor: it
may mean the person's anatomical left or the arm on the left side of the frame. First identify the
person's orientation and use the photo and context to determine which limb is
intended. Preserve that limb, then rewrite with the frame mapping explicit,
preferably naming both references, for example "her own left arm (the arm on the
right side of the frame from the viewer's perspective)." Do not change the
intended limb merely because the two reference frames use opposite left/right
words.

The verification step above already resolved each side in its "where" field, but
do NOT just copy it — you have the photo too, so CHECK it. Look at the photo and
work out which side the thing is actually on. If your reading agrees with
"where", use it. If it does not, go with what YOU see and say so in
"side_checks": the verification step can be wrong, and once the wrong side is
written into the instruction nobody downstream can tell it was ever in doubt.

When specifying left/right, you must explicitly state the reference frame —
the subject's own perspective or the viewer's perspective looking at the frame.

WHY THIS MATTERS: Anatomical left/right and frame left/right can name opposite
sides when the person faces the camera. Do not confuse that expected mapping
with a contradiction. Determine which side the named limb occupies in this
photo, preserve the intended anatomical side, and state its frame location so a
later editor or reviewer does not have to infer the mapping.

Acceptable patterns (choose any, vary your expression for natural diversity):

  Subject's own perspective:
    "her own left arm"
    "the woman's own left arm"
    "her left arm (from her own perspective)"
    "her left side (her own left)"

  Viewer's perspective:
    "the arm on the right side of the frame from the viewer's perspective"
    "the arm on the right side of the frame as seen by the viewer"
    "the right side of the frame (from the viewer's perspective)"
    "on the viewer's right side of the frame"

  Both perspectives mapped (BEST for clarity):
    "her own left arm (the arm on the right side of the frame from the viewer's perspective)"
    "the arm on the right side of the frame (her own left)"

  BAD examples (missing explicit perspective):
    "her left arm" — no mapping to the frame
    "his left arm" — no mapping to the frame
    "move the left arm" — no reference frame at all

You may use similar phrasings as long as the perspective is explicit. Vary
your wording naturally. The key is making it crystal clear which perspective
you mean.

This explicit reference-frame requirement applies to every left/right direction
in the forward instruction. An ambiguous direction can make the edit unusable.

Report one "side_checks" entry per side reference you had to settle. If the edit
never says left or right, return an empty list — do not invent entries.

Return a bare JSON object, no prose, no markdown fence:
{{
    "verdict": "<continue or drop>",
    "instruction": <a JSON string with the rewritten instruction, or null if drop>,
    "overwritten_steps": [
        <step numbers, 1-based, that a later step cancelled out; [] if none or single-step>
    ],
    "dropped": [
        "<any target point you had to drop, with the reason; [] if none>"
    ],
    "reason": "<one clause: what you changed and why>",
    "side_checks": [
        {{
            "thing": "<the part whose side you checked, e.g. 'the cheek with the logo'>",
            "instruction_said": "<the side wording in the recorded edit, e.g. 'her right cheek'>",
            "judge_said": "<what the verification step's 'where' resolved it to; empty string if it did not say>",
            "you_see": "<which side of the FRAME it is actually on, from the photo>",
            "agrees": <true|false>
        }}
    ]
}}"""




# ---------------------------------------------------------------- 03 fix
# 改写指令。三种活儿，一次调用里一起干（图是同一张 A，拆开跑等于把开销翻倍）：
#   1. 多轮序列按**最终净效果**合成一条 —— 后面的步骤会覆盖前面的
#      （辛普森动画风 → 1980 年代风，净效果只剩 1980），被覆盖的不能留在
#      改写结果里，否则指令描述的和目标图长的不是一回事。
#   2. 03 判 fail 的点按 fail_reasons 修 —— 指令说的对象图里没有/看不见，
#      改成图里真有的那个，改不动就明说改不动。
#   3. 写反向指令 I_reverse —— 我们真正要的训练样本是 A' → A（生成图进、
#      自然图出），而记录里只有 I_forward: A → A'。取反缺的信息是"A 原来
#      长什么样"，而 A 就在眼前，所以这一步必须读图。
#      四个坑：① **不许出现 restore / original / back to** —— 读反向指令的人
#      只看得见 A'，"恢复原来的发色"他不知道原来是哪种色，这条指令是废的，
#      必须写成"改成深棕色"这样的具体目标值；② 为了具体但不失自然，先给一句
#      短的（"改成深棕色"），再展开细节（"齐肩、微卷、左侧分、哑光"）；
#      ③ 指代对象要按 A' 写，凡是被 forward 改掉的属性都不能再当锚点
#      （forward 把年轻人变老人，reverse 里就不能出现"年轻女子"）；④ 去雀斑/
#      去胡茬这种删信息的单向操作，取反是欠定的，靠把 A 的细节写进去来补，
#      补不动就标 low。
FIX_INVALID_INSTRUCTION_PROMPT = """You rewrite a human-portrait image-editing instruction so that it matches both the photo you are shown and the actual end result of the edit, and then you write its reverse.

THE EDIT AS RECORDED
{edit_text}

The edit targets these taxonomy points — these are the parts we take
responsibility for, and they must end up accurate and grounded in the photo:
{targets}

VERIFICATION RESULT FROM THE PREVIOUS STEP
{judge_text}

WHAT THE PHOTO IS
The photo you are shown is the SOURCE image A — a real, unedited photograph.
Applying the edit to A would produce a target image A'. A' does not exist yet
and you cannot see it; you must infer what it looks like from the edit text.

YOUR JOB
Two things: (A) a clean forward instruction A -> A', and (B) its reverse
instruction A' -> A.

============================ PART A — FORWARD ============================
Produce ONE instruction that a user could give to an image editing model,
describing everything that happens to this photo. Keep it natural; it may be
long if the edit does many things.

RULE 1 — NET EFFECT ONLY (for multi-step edits)
The steps were applied in order, so a later step can overwrite an earlier one.
Describe only what SURVIVES at the end:
  - "make it Simpsons cartoon style" then "change it to 1980s style" -> the
    Simpsons step is gone; describe only the 1980s look.
  - "change the background to blue" then "change the background to red" ->
    the background ends up red; never mention blue.
Steps that do not conflict simply accumulate — keep all of them.
Never describe an intermediate state that no longer exists in the final image.

RULE 2 — FIX WHAT FAILED GROUNDING OR ADD MISSING TARGET EDITS
For every target point the verification marked as failing:
  - present=false or grounded=false: rewrite to refer to something visible in
    this photo. If nothing fits, drop it and say so in "dropped".
  - workable=false because the instruction omits that edit type: ADD a concrete
    edit of that type to the instruction, based on what you see in the photo
    (e.g. sitting→standing for global_pose; round→angular for facial_contour;
    short→shoulder-length for hair_length). If you cannot add a plausible one,
    drop it and say so in "dropped".

RULE 3 — KEEP EVERYTHING THAT SURVIVES
The recorded edit may also include outpainting, zooming, cropping, colour
grading, background objects or global restyling. KEEP them in the rewritten
instruction — every operation that survives to the final image must still be
described, because the instruction has to match the target image.
The taxonomy points are simply the parts we take responsibility for: those must
be accurate and grounded in the photo. Everything else you carry over as
recorded, without needing to verify it against the photo.

RULE 4 — BE GROUNDED AND USE NATURAL LANGUAGE
Refer to people and parts the way they actually appear in this photo. Use natural
human language: "the woman", "the man", "the child", "the elderly woman in the
dark suit" — not "the subject". If there is only one person, "the person" is fine;
if multiple people, add descriptors to distinguish them. Do not invent anything
you cannot see.

RULE 4b — ELIMINATE LEFT/RIGHT AMBIGUITY, IN BOTH PARTS
"her right cheek" is ambiguous in writing: it can mean the cheek that is hers
anatomically (the LEFT side of the picture, if she faces the camera) or simply
the one on the right of the frame. The recorded edit gives you no way to tell,
so never pass that ambiguity along.

The verification step above already resolved each side in its "where" field, but
do NOT just copy it — you have the photo too, so CHECK it. Look at the photo and
work out which side the thing is actually on. If your reading agrees with
"where", use it. If it does not, go with what YOU see and say so in
"side_checks": the verification step can be wrong, and once the wrong side is
written into the instruction nobody downstream can tell it was ever in doubt.

When specifying left/right, you must explicitly state the reference frame —
the subject's own perspective or the viewer's perspective looking at the frame.

WHY THIS MATTERS: If you say "her left arm", it is ambiguous — we cannot tell
if you mean HER OWN left arm (from her perspective) or the arm on the LEFT SIDE
OF THE FRAME (from the viewer's perspective). These two perspectives can be
OPPOSITE when the subject faces the camera: her own right arm appears on the
left side of the frame to the viewer. Without an explicit reference frame, the
instruction becomes contradictory and unusable.

Acceptable patterns (choose any, vary your expression for natural diversity):

  Subject's own perspective:
    "her own left arm"
    "the woman's own left arm"
    "her left arm (from her own perspective)"
    "her left side (her own left)"

  Viewer's perspective:
    "the arm on the right side of the frame from the viewer's perspective"
    "the arm on the right side of the frame as seen by the viewer"
    "the right side of the frame (from the viewer's perspective)"
    "on the viewer's right side of the frame"

  Both perspectives mapped (BEST for clarity):
    "her own left arm (the arm on the right side of the frame from the viewer's perspective)"
    "the arm on the right side of the frame (her own left)"

  BAD examples (missing explicit perspective):
    "her left arm" — ambiguous
    "the woman's left arm" — ambiguous
    "move the left arm" — no reference frame at all

You may use similar phrasings as long as the perspective is explicit. Vary
your wording naturally. The key is making it crystal clear which perspective
you mean.

This applies to Part A and Part B alike. It matters most in Part B: whoever
holds A' cannot ask which side you meant, and a reverse instruction that edits
the wrong cheek is a wrong training pair, not a slightly-off one.

Report one "side_checks" entry per side reference you had to settle. If the edit
never says left or right, return an empty list — do not invent entries.

============================ PART B — REVERSE ============================
Now write the instruction that undoes Part A: given A', turn it back into A.
This reverse instruction is the one we actually train on, so it has to stand on
its own next to A' — with A nowhere in sight.

RULE 5 — THE READER OF THE REVERSE INSTRUCTION HAS NEVER SEEN A
This is the single most important rule in Part B. Whoever executes the reverse
instruction sees ONLY A'. They do not know what the photo looked like before,
they cannot look it up, and there is no "original" available to them. So any
phrasing that POINTS BACK at an unseen state is an empty instruction:
"restore the original hair colour", "change it back to how it was", "undo the
filter", "make it match the source photo", "give her back her natural look".
All of these tell the reader nothing they can act on.

Every change must instead be stated as a CONCRETE TARGET VALUE, exactly as you
would phrase a fresh edit on A' if you had never seen A:
  BAD:  "restore her original hair colour"
  GOOD: "change her hair to dark brown"
  BAD:  "return the scene to its original tone"
  GOOD: "regrade the scene to a cool blue tone"
  BAD:  "put the podium back the way it was"
  GOOD: "replace the wooden lectern with a modern blue podium and two
         transparent teleprompter panels on stands"
  BAD:  "undo the grain and restore the original framing"
  GOOD: "remove the film grain for a clean digital finish, and crop to a
         half-body composition with the speaker at the lower left"

Read your finished reverse instruction back to yourself once, pretending you
have never seen this photo. If any clause leaves you asking "back to WHAT?",
rewrite that clause with the value you can see in the photo.

RULE 6 — SHORT CLAIM FIRST, THEN THE DETAIL
Being concrete must not turn the instruction into a spec sheet. Write each
change as a short plain clause first, then expand it. Do not cram every
attribute into one noun phrase.
  "Change her hair to dark brown — shoulder-length, loosely wavy, parted on the
   left, with a soft matte finish rather than shine."
  "Regrade the scene to a cool blue tone: bluish-white stage lighting, a neutral
   grey-blue background, and no warm cast on the skin."
This applies to EVERY change in the reverse instruction, including the ones
outside the taxonomy (colour grading, film grain, background objects, framing).
Those you do not have to verify against the photo, but you DO have to state them
as concrete target values rather than as "the original".

WORKED EXAMPLE
Forward: "Give the man at the lectern a raised speaking gesture, shift the scene
to a warm golden grade, add vintage film grain, and replace the modern blue
podium with an ornate wooden lectern."

  BAD reverse — every clause points at something the reader cannot see:
    "Restore the speaker's original hand position, revert the colour grading
     back to the original tone, remove the grain to return the image to its
     unedited look, and put the original podium back."

  GOOD reverse — every clause is a concrete edit on A':
    "Lower the speaker's right hand to a resting pose — arm extended toward the
     lectern, fingers visible near its surface and partly occluded by it.
     Regrade the scene to a cool blue tone: blue stage lighting, a deep blue
     background, no warm cast on his face or suit. Remove the film grain for a
     clean digital finish. Replace the ornate wooden lectern with a modern blue
     podium and two transparent teleprompter panels on stands."

  Note what changed: the BAD version and the GOOD version describe the same
  edit, but only the GOOD one can actually be executed by someone holding A'.

RULE 7 — READ THE RESTORED STATE OFF THE PHOTO, POINT BY POINT
For EVERY taxonomy point listed above, report what that point looks like in
this photo ("in_source") and what the edit turns it into ("in_target").
"in_source" is the load-bearing part of the whole reverse instruction: it must
be a concrete visual description that someone could reproduce without seeing
this photo — "dark brown, shoulder-length, loosely wavy, parted on the left",
NOT "the original hair", "as it was", "her natural colour". Those are useless:
whoever reads the reverse instruction cannot see A.
Then write the reverse instruction so that it names those values explicitly.

RULE 8 — REFER TO THE PERSON AS THEY APPEAR IN A', NOT IN A
The reverse instruction is read alongside A', so every noun in it must match A'.
Any attribute the forward edit CHANGED can no longer be used to point at the
subject:
  - forward "turn the young woman into an elderly woman" -> the reverse must say
    "the elderly woman", never "the young woman".
  - forward "make her hair platinum blonde" -> the reverse cannot identify her
    as "the brunette".
Anchor on whatever the edit left untouched (position in frame, clothing,
surroundings) and on the post-edit values of whatever it changed.
Put that description in "subject_ref" and use it in the instruction.

RULE 9 — FLAG WEAK REVERSIBILITY
Some forward edits destroy information: removing freckles, shaving stubble,
smoothing skin. Reversing them is under-determined — "add freckles" can be
satisfied a thousand ways, only one of which is A. Since you CAN see A, push as
much of its detail into the reverse instruction as still reads like something a
person would say (RULE 6 is how you fit it in). If even that leaves the result
badly under-determined, set "reversibility" to "low" and say what cannot be
pinned down.

RULE 10 — FLAG GEOMETRY CHANGES
If the forward edit outpaints, crops, zooms or otherwise changes the frame, then
A' and A do not share a canvas and reversing it means changing the framing. Set
"geometry_changed" to true and describe the target framing concretely in the
reverse instruction too ("crop to a half-body composition with the speaker at
the lower left", never "restore the original framing").

Return a bare JSON object, no prose, no markdown fence:
{{
    "instruction": "<the rewritten FORWARD instruction, natural English>",
    "overwritten_steps": [
        <step numbers, 1-based, that a later step cancelled out; [] if none or single-step>
    ],
    "dropped": [
        "<any target point you had to drop, with the reason; [] if none>"
    ],
    "reason": "<one clause: what you changed and why>",
    "side_checks": [
        {{
            "thing": "<the part whose side you checked, e.g. 'the cheek with the logo'>",
            "instruction_said": "<the side wording in the recorded edit, e.g. 'her right cheek'>",
            "judge_said": "<what the verification step's 'where' resolved it to; empty string if it did not say>",
            "you_see": "<which side of the FRAME it is actually on, from the photo>",
            "agrees": <true|false>
        }}
    ],
    "reverse": {{
        "instruction": "<the REVERSE instruction, to be read alongside A'; every change stated as a concrete target value — no 'original', 'restore' or 'back to'>",
        "subject_ref": "<how to point at the subject in A', using only attributes the edit did not change or their post-edit values>",
        "restored_state": [
            {{
                "category": "<category of the point>",
                "subcategory": "<subcategory of the point>",
                "in_source": "<concrete visual description of this point in THIS photo>",
                "in_target": "<what the forward edit turns it into>"
            }}
        ],
        "reversibility": "<high|low>",
        "reversibility_reason": "<one clause; required when low: what cannot be pinned down>",
        "geometry_changed": <true|false>
    }}
}}"""


# ---------------------------------------------------------------- 04 verify reverse
# 复核 03 写出来的反向指令，不干净就重写。要开 VLM（读 A）。
#
# 为什么不用规则拦：试过禁词表（restore / original / back to），两头都不准 ——
# `turn his head back to face the camera` 是标准 head_pose 编辑却被拦，
# `bring back her natural look` 是废指令却放行。误伤比漏网更糟，模型改不掉
# 那个词只会空转重试。措辞干不干净是语义问题，只能让模型读一遍。
#
# 为什么要读图：修复时得填具体值。体系内的点 restored_state 里有，但非体系
# 操作（调色、颗粒、背景物件、景别）的具体值只在 A 里，不读图补不出来。
#
# 查四件事：① **体系内的点逐点查** —— 每个点在正文里由哪句话承载，原样引出来，
# 引不出来就是压根没写；然后判这句话够不够具体。这一档卡得最严，因为体系内的
# 点是我们唯一承诺质量的部分。② 自足性 —— 整条正文里还有没有指向读者看不见
# 的状态；③ 指代 —— subject_ref 有没有拿被编辑掉的属性当锚点；④ 落地 ——
# 说的目标值图里对不对得上。
#
# ① 单列一档是因为实测漏过：一条 figure 点写成 "the original slim feminine
# upper-body proportions"，形容词一堆看着挺具体，模型扫过去就放行了。逐点报、
# 逼它把承载句引出来，才藏不住 —— 和 02 的 grounding 是同一个道理。
#
# **审和改拆成两个 prompt**（REVIEW / REWRITE），一次调用里合着干过，出过这个
# 错：pico_sft_80868_v0 的 reason 明写 "no rewrite was needed"、side_ambiguity
# 也判"措辞正确"，可 changed=True，输出的指令把方向翻反了（正向"往内移"，
# 反向也写成"往内移"）。判的和改的是同一次生成，自相矛盾没人拦。拆开之后
# reviewer 压根不产出指令，它说 ok 就没有任何东西被改写，这类矛盾在结构上没了。
#
# 顺带把**方向**加进 reviewer 的检查项（kind=direction）。restored_state 里
# 逐点存了 in_source / in_target，反向指令必须朝 in_source 去 —— 之前这两个
# 字段只是摆在 prompt 里当背景，没人拿它当判据。
VERIFY_REVERSE_REVIEW_PROMPT = """You audit a reverse image-editing instruction. You do NOT rewrite it.

WHAT YOU ARE LOOKING AT
The photo shown to you is the SOURCE image A — a real, unedited photograph.
A forward edit turns A into a target image A'. A' does not exist yet and you
cannot see it; infer what it looks like from the forward instruction below.

FORWARD INSTRUCTION (A -> A')
{forward_text}

REVERSE INSTRUCTION UNDER AUDIT (A' -> A)
{reverse_text}

THE SAME INSTRUCTION, ONE NUMBER PER WORD
Every word carries the number printed in front of it. You point at a clause by
giving the number of its first word and the number of its last word. You never
retype the words — there is nothing to copy and nothing to get wrong.
{numbered_text}

HOW IT REFERS TO THE SUBJECT
{subject_ref}

STATES IT CLAIMS TO RESTORE
Each point below prints exactly two states, each with its own number.
{restored_text}

THE SITUATION THE REVERSE INSTRUCTION IS USED IN
Someone is handed A' and this reverse instruction, and nothing else. They have
never seen A. They cannot look it up. They must be able to produce A from what
the instruction says.

YOUR JOB IS TO JUDGE, NOT TO FIX
Someone else rewrites it afterwards, using only what you report. So a problem you
do not write down does not get fixed, and a problem you invent causes a pointless
rewrite. Report what is actually wrong, and nothing else.

CHECK 1 — THE TAXONOMY POINTS, ONE BY ONE (the strict one)
The states listed above are human-portrait edits this project takes
responsibility for. Everything else in the instruction (colour grading, film
grain, background objects, framing) only has to be carried along; THESE have to
be right. So audit them individually, not as a group.

For each one, find the clause in the reverse instruction that carries it and give
its word range: "span_start" is the number printed on its first word,
"span_end" the number on its last. Take the whole clause, not a fragment of it.
If there is no such clause, the point was never expressed — set both to 0 and
mark it not clear.

Then ask: reading only that clause, holding only A', would someone produce the
state described under "in this photo (A)"? It is NOT clear if the clause:
  - points at an unseen state — "restore the original proportions"
  - names only a direction or degree without a value — "make her slimmer",
    "a more youthful face", "the original slim proportions" (slim compared to
    what? the reader has no reference)
  - is vaguer than the "in this photo (A)" description you were given, i.e. the
    detail was available and got dropped on the way into the instruction
A clause is clear when it names a value someone could hit without ever seeing A:
"shoulder-length dark brown hair, loosely wavy, parted on the left", "a slim
build with narrow shoulders and a straight waistline, no visible muscle
definition".

Beware of near-misses: "the original slim feminine upper-body proportions" LOOKS
specific because of the adjectives, but "original" makes the whole phrase point
backwards and "slim" is a comparison with nothing to compare to. Mark it not
clear.

Then, separately, work out WHERE that clause lands the reader — and do it in this
order, because getting it backwards is the single most common mistake here.

First write down, in "ends_at", the state the clause drives the picture TO. Just
read the clause and say what you would end up with; do not think about the forward
edit at all yet.

Then read the two numbered states printed for this point and decide which one
"ends_at" matches. Put that state's number in "matched_state_id". The numbers run
in one sequence across the whole listing, so a number belonging to a different
point is simply a wrong answer. Use 0 only when the clause names no end state.

You are not being asked which state SHOULD be matched, you are being asked which
one the clause actually lands on. It ought to be the "in this photo (A)" state —
landing there is the entire purpose of a reverse instruction. When it lands on the
post-edit state instead, give that state's number: that finding is the whole
reason this audit exists, and rounding it off to the other number hides it.

Compare STATES, not verbs, and never decide this by looking at the forward
instruction's wording. When the forward edit REMOVED something, A still contains
it, so a correct reverse instruction ADDS it back — "add the microphone into his
hand" is the right reverse of "remove the microphone", and it is not "repeating
the edit" even though the word "add" appears nowhere in the forward instruction.
Likewise a correct reverse of "make her smile" says "make her neutral". The
printed "in this photo (A)" text is the authority; if "ends_at" matches it, its
number is the answer, however the forward instruction happens to be phrased.

The post-edit state's number is right only when "ends_at" genuinely matches that
value — the reverse restates the edit's outcome, e.g. forward "move the leg
inward" and reverse also "move the leg inward". Same trap with raise/lower,
open/close, younger/older, lighter/darker, wider/narrower.

CHECK 2 — EVERYTHING ELSE IN THE INSTRUCTION
Now the clauses that are NOT taxonomy points — colour grading, film grain,
background objects, framing, the way the subject is referred to. Report these in
"other_issues"; never repeat anything already covered by CHECK 1.

"other_issues" is a list of DEFECTS. An entry is justified only when executing
that clause while holding only A' would produce something other than A.
Leave the list empty when nothing fails; an empty list is the normal outcome for
a good instruction, not a missed opportunity.
Not defects: a clause being longer than necessary, redundant, or not strictly
needed; a clause carrying along a detail that already matches A; wording you
would have phrased differently. Only report what is actually WRONG.

Every entry carries "must_change", and you have to commit to it: true means this
clause MUST be edited, false means you looked and it turns out to be correct.
Only the true ones get rewritten. So if you work through a clause and conclude it
is right after all — a direction clause that does aim back at A, a side reference
that is unambiguous here — write it up with "must_change": false rather than
leaving it out; that is a useful record, and it changes nothing downstream. What
you must never do is describe a clause as correct in "problem" and still set
"must_change": true, because then a correct clause gets sent off to be rewritten
and comes back worse.

  (a) Self-sufficiency. Does the clause point at a state the reader cannot see?
      "restore the original tone", "undo the filter", "match the source photo"
      name no value and are unusable. Judge the MEANING, not the vocabulary:
      "turn his head back to face the camera" is fine — it says where the head
      ends up. "Restore the cracked plaster on the wall" is fine — it says what
      should be there. The test is whether the reader is left asking
      "back to WHAT?".
  (b) Subject reference. The reader sees A', so every noun must match A'. An
      attribute the forward edit CHANGED cannot point at the subject: if the
      edit turns a young woman elderly, the reverse cannot say "the young
      woman". Anchor on what the edit left untouched, or on post-edit values.
  (c) Grounding. The values named are supposed to describe THIS photo, since
      executing the instruction should reproduce A. Check them against the
      photo and flag whatever it contradicts.
  (d) Left/right. You have the photo, so you are the last step that can settle
      which side is meant — after this nobody sees A again. Things to catch:
      (1) an unresolved side with NO reference frame ("the left arm", "left arm" —
      neither anatomical subject nor viewer frame specified), (2) a WRONG one (the
      instruction says the right of the frame but the thing is plainly on the
      left), and (3) MIXED reference frames when they CONFLICT ("her left arm on
      the right side of the frame" — confusing because anatomical and viewer
      perspectives point to the same limb but name opposite directions).
      All are kind "side_ambiguity".

      Acceptable fixes, in order of preference:
      BEST: "her left arm (the arm on the right side of the frame)" — both frames mapped
      GOOD: "the arm on the right side of the frame" — viewer frame only
      GOOD: "her left arm" — anatomical frame only, with clear subject
      BAD:  "the left arm" — no reference frame at all

      Do NOT let unresolved or conflicting side references through. Editing the
      wrong side produces a wrong training pair.
  (e) DIRECTION, for these non-taxonomy clauses only. The taxonomy points already
      got their direction judged in CHECK 1 via "matched_state_id" — do NOT
      report those clauses here again.
      Read this carefully, it is easy to get backwards: aiming at the state in
      the photo you are looking at (A) is CORRECT. That is the whole job of a
      reverse instruction. A clause is only wrong when it aims at the POST-EDIT
      value instead — when it repeats the forward edit. So if the forward says
      "brighten the background" and the reverse also says "brighten the
      background", that is wrong; if the reverse says "darken the background back
      to the deep shade visible here", that is right, even though it is
      describing this photo.
      Compare VALUES, not verbs. A clause naming the same object or the same verb
      as the forward instruction is not evidence of anything — "move her off the
      left rock and back onto the middle rock" mentions both rocks the forward
      edit mentioned, and is a correct reverse. Only flag it when you can say
      which post-edit value it is driving toward. Kind is "direction".

Both lists describe the instruction UNDER AUDIT. You are not proposing wording.

OUTPUT
{{
    "taxonomy_clarity": [
        {{
            "point_id": <the number printed on the point this entry is about>,
            "analysis": "<work this point out here, in prose, BEFORE filling in anything below: read out the words your span covers, say what state that clause drives the picture to, then say which numbered state that is. The fields below record what you conclude here; they are not a place to decide it>",
            "span_start": <the number on the first word of the clause carrying this point; 0 if the instruction never expresses the point>,
            "span_end": <the number on its last word; 0 when 'span_start' is 0>,
            "clear": <true|false>,
            "ends_at": "<the state this clause drives the picture TO, in your own words, decided from the clause alone — the state itself, spelled out, never a bare label like \\"A\\" or a state number; empty string when 'span_start' is 0>",
            "matched_state_id": <the number of the state 'ends_at' matches; 0 when 'span_start' is 0, or when the clause names no end state at all>,
            "why": "<one clause; when 'clear' is false, name the value that is missing or the direction that is wrong>"
        }}
    ],
    "other_issues": [
        {{
            "analysis": "<what you examined and what you concluded, before the fields below>",
            "span_start": <the number on the first word of the clause you examined; 0 when the problem is with HOW IT REFERS TO THE SUBJECT rather than with any clause of the instruction>,
            "span_end": <the number on its last word; 0 when 'span_start' is 0>,
            "kind": "<self_sufficiency|subject_ref|grounding|side_ambiguity|direction>",
            "problem": "<what a reader holding only A' cannot do with it, or what the photo contradicts; if you concluded it is correct, say why>",
            "must_change": <true if this clause has to be edited, false if you examined it and it is correct as written>
        }}
    ],
    "reason": "<one clause: why it holds up, or the single most important thing wrong with it>"
}}

"taxonomy_clarity" must report every point listed above at least once. When one
point covers several people or several body parts and the instruction handles
them separately, report it once per person or part — same "point_id", its own
span each time. That is expected, not a mistake.

HOW TO ANSWER
Your reply is one JSON object and nothing else. The thinking still has to happen,
and the place for it is the "analysis" field of each entry — it sits ahead of the
fields that record your conclusions because that is the order to do it in. The
mistakes this audit exists to catch are mistakes of haste, and every one of them
is visible to you if you write the reasoning out there instead of going straight
for the numbers.

Work in this order.

Step 1 — read the two numbered states of each point and say which one is the
photo in front of you. You can SEE A. If the "in this photo (A)" line does not
describe the photo you are looking at, say so — the lines may have reached you
swapped, and everything downstream depends on which is which.

Step 2 — for each point, read out the words your span covers, say in your own
words where that clause lands the reader, and only THEN look at the two numbered
states to see which one you landed on. In that order. Deciding the direction
first and then hunting for a state that fits it is how this gets answered
backwards.

Step 3 — go through the whole instruction once more for the non-taxonomy
problems: self-sufficiency, subject reference, grounding against the photo,
left/right.

Step 4 — VERIFY YOUR OWN ANSWER before you send it. Walk each of these, and if
one fails, fix the answer rather than shipping it:
  - Does every span cover the WHOLE clause? Read the numbered words from
    "span_start" to "span_end" back to yourself. If the run stops mid-clause, or
    picks up words belonging to a neighbouring one, widen or narrow it.
  - Is every "matched_state_id" one of the two numbers printed for THAT point?
    A number from another point's pair is a wrong answer even when its text
    happens to fit.
  - Does each "matched_state_id" actually agree with what you wrote in
    "ends_at"? Reread the state with that number. If "ends_at" describes the
    post-edit state, the post-edit state's number is the answer, no matter how
    right the clause feels. This single check is the one most often failed.
  - Is every "ends_at" an actual description of a state — the hair, the pose, the
    background, spelled out? "A", "A-prime" and bare state numbers are not
    states; they are labels, and an entry carrying one has skipped the only step
    that makes the rest of it trustworthy.
  - Does any entry in "other_issues" cover a span you already judged in
    "taxonomy_clarity"? Each clause is judged once. "other_issues" is for the
    clauses that are NOT taxonomy points.
  - For every "other_issues" entry, does "must_change" agree with what "problem"
    actually says? If the text concludes the clause is correct, "must_change" is
    false. An entry that says "this correctly aims back at A" with
    "must_change": true is the contradiction to catch here.

Then send the JSON object, and nothing besides it."""


# 改写。只在 reviewer 判 needs_rewrite 时调用，输入带着 reviewer 逐条列出的问题。
# 不重复审一遍 —— 它的活儿就是把点名的毛病改掉，别的一个字不动。
VERIFY_REVERSE_REWRITE_PROMPT = """You rewrite a reverse image-editing instruction so that the problems found in it are gone.

WHAT YOU ARE LOOKING AT
The photo shown to you is the SOURCE image A — a real, unedited photograph.
A forward edit turns A into a target image A'. A' does not exist yet and you
cannot see it; infer what it looks like from the forward instruction below.

FORWARD INSTRUCTION (A -> A')
{forward_text}

THE REVERSE INSTRUCTION AS IT STANDS (A' -> A)
{reverse_text}

THE SAME INSTRUCTION, ONE NUMBER PER WORD
You do not retype this instruction. You return a list of edits, each naming the
range of word numbers it replaces. Every word you do not name stays exactly as it
is — that is the point of working this way, and it is what makes an untouched
clause provably untouched.
{numbered_text}

HOW IT REFERS TO THE SUBJECT
{subject_ref}

STATES IT MUST RESTORE
{restored_text}

WHAT AN AUDIT FOUND WRONG WITH IT
Each problem names the range of words it sits on.
{problems_text}

THE SITUATION THE REVERSE INSTRUCTION IS USED IN
Someone is handed A' and your rewritten instruction, and nothing else. They have
never seen A. They cannot look it up. They must be able to produce A from what
your instruction says.

WHAT TO DO
Fix exactly what the audit listed, and nothing else. Do not re-audit the
instruction and do not polish clauses it did not complain about — a clause you
never name is a clause that still matches A.

Your edits stay inside what the audit named. Each edit lands on a range the audit
pointed at (a word or two either side is fine when the grammar needs it), and no
two edits overlap. Two of the listed problems are not ordinary ranges:
  - a taxonomy point the instruction never expresses is listed as missing; answer
    it with an edit whose range is 0 to 0, and whose "replacement" is the new
    clause to append at the end
  - a problem with HOW IT REFERS TO THE SUBJECT belongs to the "subject_ref"
    field; fix it there and return no edit for it

  - Missing or vague value → put the concrete value in, read off the photo and
    off the "in this photo (A)" descriptions. Keep it natural: a short plain
    clause first, then the detail ("change her hair to dark brown —
    shoulder-length, loosely wavy, parted on the left"), rather than one
    overloaded noun phrase.
  - Wrong direction → point the clause at the "in this photo (A)" value. This is
    the one to be most careful with: the clause probably reads fine, so it is
    tempting to leave it. If the forward instruction says "move the leg inward",
    your reverse says "move it outward", and it names where it ends up.
  - Bad subject reference → anchor on something the forward edit did not touch.
  - Left/right → use an explicit reference frame. WHY: "her left arm" is ambiguous — we cannot tell if you mean HER OWN left arm (from her perspective) or the arm on the LEFT SIDE OF THE FRAME (from the viewer's perspective). These can be OPPOSITE when she faces the camera. Without explicit perspective, the instruction becomes contradictory.
    Acceptable patterns (choose any, vary naturally):
      Subject's own: "her own left arm", "the woman's own left arm", "her left (from her own perspective)"
      Viewer's: "the arm on the right side of the frame from the viewer's perspective", "the right side of the frame as seen by the viewer"
      Both mapped (BEST): "her own left arm (the arm on the right side of the frame from the viewer's perspective)"
    BAD: "her left arm", "the woman's left arm", "the left arm" — ambiguous or no reference frame
  - Value the photo contradicts → use what you actually see.

Keep every change the instruction was covering, including the non-taxonomy ones
(colour grading, film grain, background objects, framing) — dropping them would
make it stop matching A. That happens by itself for the words you leave alone;
watch for it inside your own replacements. If a problem genuinely cannot be
fixed, delete the offending clause instead of leaving it broken — give its range
an empty "replacement" — and say so in "reason".

OUTPUT
{{
    "edits": [
        {{
            "analysis": "<which listed problem this edit answers, what concrete value you are putting in, and where you read that value off — the photo, or the 'in this photo (A)' description>",
            "answers": [<the numbers of the listed problems this edit fixes, usually one, e.g. [2]>],
            "span_start": <the number on the first word this edit replaces; 0 to append a new clause at the end>,
            "span_end": <the number on the last word it replaces; 0 when 'span_start' is 0>,
            "replacement": "<the words that take the place of that range, written out in full; empty string to delete the range outright>"
        }}
    ],
    "subject_ref": "<how the instruction points at the subject in A'; repeat it unchanged unless a listed problem is about it>",
    "reason": "<one clause: what you changed>"
}}

Every listed problem has to be answered — by an edit naming its number, or, for a
problem about HOW IT REFERS TO THE SUBJECT, by the "subject_ref" field. An edit
that answers no listed problem is a clause being polished for no reason; do not
send one.

HOW TO ANSWER
Your reply is one JSON object and nothing else. The thinking still has to happen,
and the place for it is the "analysis" field of each edit — it comes before the
span and the replacement because that is the order to do it in.

Step 1 — for each problem the audit listed, say what you are going to change and
what concrete value you are putting in. Read the values off the photo and off the
"in this photo (A)" descriptions; do not invent one.

Step 2 — for each one, read the numbered words the audit pointed at, settle the
exact range your replacement takes over, and write the replacement out in full.

Step 3 — VERIFY YOUR OWN EDITS before you send them. Walk each of these, and if
one fails, fix the edit rather than shipping it:
  - Read each replacement in place of its range, with the words on either side
    still attached. Does the sentence still run? A range that starts or stops
    mid-phrase usually needs to be a word or two wider.
  - Hand the result to someone holding only A', who has never seen A. Can they
    execute your replacement? Any word like "original", "restore", "back to how
    it was", "its former ..." that is not followed by the actual value is a
    clause they cannot execute — put the value in.
  - For each state the audit complained about: does your replacement drive the
    picture to the "in this photo (A)" value? Compare the end states, not the
    verbs. If it would land on the "after the forward edit (A')" value, it is
    backwards — a reader following it would keep the edit instead of undoing it.
  - Read your replacement next to the forward instruction. If it says the same
    thing the forward instruction says, it is backwards.
  - Did every listed problem get answered, and did you send no edit besides?
  - Does any left/right wording name the viewer's side of the frame?

Then send the JSON object, and nothing besides it."""
