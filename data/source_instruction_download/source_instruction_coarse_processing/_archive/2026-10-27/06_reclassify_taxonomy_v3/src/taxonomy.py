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
                "details": "finger heart, thumbs-up, victory/peace sign, fist, handshake, folded hands, interlocked fingers, Vulcan salute, resting chin on hands, chest out, dropped shoulders, tucking stomach, lifting hips, etc.",
            },
        ],
    },
    # ----------------------------------------------------------------
    # 人物整体 (Whole Person - Macro Pose & Scale)
    # ----------------------------------------------------------------
    "whole_person_editing": {
        # 输入原图：整个人在画面里，头到脚。这一类确实是整体判定 ——
        # 改身高比例、改全身姿态，缺了脚就无从谈起。
        "input_requirements": (
            "the entire body must be inside the frame, head to feet, since the "
            "edit changes overall proportion or whole-body pose"),  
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
- If the edit changes NOTHING in this taxonomy, return an empty "categories" list.

Things that are deliberately OUT of scope:
  * global restyling / stylization (comic, anime, Van Gogh, 1950s, vintage)
  * adding or removing a whole person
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


# ---------------------------------------------------------------- 03 judge
# 读图判两件事，逐个编辑点报，不许只回一个总的 pass/fail —— fail 时要指名道姓说
# 哪个对象找不到、图里实际是什么，04 才知道该改哪里。
#   1. **grounded** —— 指令点名的对象图里真的有吗、看得见吗（依赖指令文本）
#   2. **区域够不够编** —— 那块区域在哪、多大、撑不撑得起这个类别（依赖 01 的类别）
#
# 两件事并在同一个 grounding[] 数组里，不并排放两个数组：它们本来就是同一个
# 列表 —— 都是"一个体系点一条"，条数一模一样，分开写等于把 category/subcategory
# 写两遍。
#
# 第 2 件事原来在 02。挪回来是因为它依赖类别 → 依赖指令，是记录级的，而 02 已经
# 改成纯图片级（按图去重，41% 的记录共图）。上次把它挪去 02 的理由是"不需要指令
# 文本"，那点没错，错在它需要**类别**，所以无论如何都是记录级的。
#
# 区域大小要**用话说**，不要 bbox：坐标和百分比模型基本靠编，"她的脸占画面高度
# 约三分之一"这种人话反而可核。同理只问要求、不问景别 —— 让模型从 close-up /
# half-body / full-body 里挑标签的那版实测 5 条全判 half-body、全 ok，从没拒过谁，
# 而它自己写的 note 分明是"从头到腰以下、讲台在前景"这种人话。信息本来就在，
# 是被压成标签之后才失真的。TAXONOMY 的 input_requirements 里也因此不出现景别词。
JUDGE_VALID_INSTRUCTION_PROMPT = """You verify that a human-portrait editing instruction can actually be carried out on the photo you are shown.

THE EDIT
{edit_text}

The edit targets these taxonomy points, each with what it needs from the photo:
{targets}

FOR EVERY TARGET POINT LISTED ABOVE, answer separately:

  - "looked_for": name the concrete thing you searched the photo for — "the
    speaker's right hand", "her eyebrows". If the instruction says "the woman in
    the black coat", that is what you look for.
  - "present" / "visible": is it actually there, and clear and unoccluded enough
    to be edited? If you cannot find it, say in "note" exactly what you see
    instead — never answer with a bare "no".
  - "where": where in the frame that region sits, in words — "the woman's face,
    upper left, turned three-quarters toward the camera"; "both hands, resting
    on the railing along the bottom edge". No coordinates, no bounding boxes,
    no percentages — describe it the way a person would.
  - "how_big": how much of the picture it takes up, in words — "her face fills
    about a third of the frame height"; "the hands are tiny, each about a
    fingernail's width".
  - "workable": does the photo meet what this point "requires", and is the
    region big enough and clear enough to actually edit?

This is a COARSE filter, not a measurement. Reject only what is plainly
impossible — a face edit where the face is a few pixels across, a hand gesture
where the hands are out of frame. When in doubt, pass. Do not grade the
photograph: an earlier step already decided this is a portrait and scored how
good it looks. Do not answer with a shot-size label ("close-up", "half-body") —
what matters is whether the region is workable, not what the framing is called.

RULES:
- One grounding entry per TARGET POINT listed above — not one per person in the
  photo. If the edit applies to multiple people but maps to a single taxonomy
  point (e.g. "face_editing / micro_expression" for two subjects), write ONE
  entry and set "looked_for" to cover all of them (e.g. "both children's faces").
  The edit must be achievable for every person the instruction applies to — if
  any one of them fails (face too small, occluded, out of frame), mark
  workable=false for the whole entry.
- Judge ONLY the human-portrait target points listed above. The edit may contain
  other steps (outpainting, zooming, color grading, background objects) — ignore
  them completely, they are not what we are checking.
- Base every answer on what you can SEE. Never assume something is present
  because the instruction mentions it.
- "pass" means every target point is present, visible AND workable.

Return a bare JSON object, no prose, no markdown fence:
{{
    "grounding": [
        {{
            "category": "<category of the point>",
            "subcategory": "<subcategory of the point>",
            "looked_for": "<the concrete thing you searched the photo for>",
            "present": <true|false>,
            "visible": <true|false>,
            "where": "<where in the frame that region sits, in words — no coordinates>",
            "how_big": "<how much of the picture it takes up, in words>",
            "workable": <true|false>,
            "note": "<what you actually see; if not present, say what is there instead>"
        }}
    ],
    "verdict": "<pass|fail>",
    "fail_reasons": [
        "<one concrete reason per failing point, naming the object that could not be found or the region that is too small; empty list if pass>"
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

RULE 2 — FIX WHAT FAILED GROUNDING
For every target point the verification marked as not present or not visible,
rewrite that part so it refers to something actually visible in this photo. If
the photo genuinely has nothing that could stand in for it, drop that part and
say so in "dropped".

RULE 3 — KEEP EVERYTHING THAT SURVIVES
The recorded edit may also include outpainting, zooming, cropping, colour
grading, background objects or global restyling. KEEP them in the rewritten
instruction — every operation that survives to the final image must still be
described, because the instruction has to match the target image.
The taxonomy points are simply the parts we take responsibility for: those must
be accurate and grounded in the photo. Everything else you carry over as
recorded, without needing to verify it against the photo.

RULE 4 — BE GROUNDED
Refer to people and parts the way they actually appear in this photo ("the man
in the dark suit at the lectern", not "the person"). Do not invent anything you
cannot see.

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
VERIFY_REVERSE_PROMPT = """You audit a reverse image-editing instruction and rewrite it if it does not hold up.

WHAT YOU ARE LOOKING AT
The photo shown to you is the SOURCE image A — a real, unedited photograph.
A forward edit turns A into a target image A'. A' does not exist yet and you
cannot see it; infer what it looks like from the forward instruction below.

FORWARD INSTRUCTION (A -> A')
{forward_text}

REVERSE INSTRUCTION UNDER AUDIT (A' -> A)
{reverse_text}

HOW IT REFERS TO THE SUBJECT
{subject_ref}

STATES IT CLAIMS TO RESTORE
{restored_text}

THE SITUATION THE REVERSE INSTRUCTION IS USED IN
Someone is handed A' and this reverse instruction, and nothing else. They have
never seen A. They cannot look it up. They must be able to produce A from what
the instruction says.

CHECK 1 — THE TAXONOMY POINTS, ONE BY ONE (the strict one)
The states listed above are human-portrait edits this project takes
responsibility for. Everything else in the instruction (colour grading, film
grain, background objects, framing) only has to be carried along; THESE have to
be right. So audit them individually, not as a group.

For each one, find the clause in the reverse instruction that carries it and
QUOTE IT VERBATIM in "stated_as". If you cannot find such a clause, the point
was never expressed — quote the empty string and mark it not clear.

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

CHECK 2 — EVERYTHING ELSE IN THE INSTRUCTION
Now the clauses that are NOT taxonomy points — colour grading, film grain,
background objects, framing, the way the subject is referred to. Report these in
"other_issues"; never repeat anything already covered by CHECK 1.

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

THEN REWRITE
If anything failed either check, produce a corrected reverse instruction, using
the photo to fill in concrete values. Keep it natural: a short plain clause
first, then the detail ("change her hair to dark brown — shoulder-length,
loosely wavy, parted on the left"), rather than one overloaded noun phrase.
Keep every change the instruction was covering, including the non-taxonomy ones
— dropping them would make it stop matching A.
If nothing failed, return the instruction verbatim.

Both lists describe the instruction UNDER AUDIT, not your rewrite.

OUTPUT
{{
    "taxonomy_clarity": [
        {{
            "category": "<category of the point>",
            "subcategory": "<subcategory of the point>",
            "stated_as": "<the clause carrying this point, quoted verbatim from the instruction under audit; empty string if it never expresses the point>",
            "clear": <true|false>,
            "why": "<one clause; when false, name the value that is missing>"
        }}
    ],
    "other_issues": [
        {{
            "quote": "<the exact clause that fails>",
            "kind": "<self_sufficiency|subject_ref|grounding>",
            "problem": "<what a reader holding only A' cannot do with it, or what the photo contradicts>"
        }}
    ],
    "instruction": "<the final reverse instruction — rewritten if anything failed, verbatim if not>",
    "subject_ref": "<the final way of pointing at the subject in A'>",
    "reason": "<one clause: what you changed and why, or why it was already fine>"
}}

"taxonomy_clarity" must have exactly one entry per point listed above, in the
same order.

Your entire reply is this JSON object. Do not write a sentence before it, do not
announce what you are about to do, do not wrap it in a code fence. Start your
reply with {{ and end it with }}."""
