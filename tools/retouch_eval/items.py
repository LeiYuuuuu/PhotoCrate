"""测评题：用户说的话 = 期望。期望是空格分开的检查项（写法见 probe.check），全部满足才算对。

特殊期望：
  NONE   不该给调色参数（问功能位置 / 无关问题）
  LOCAL  只靠全局滑块做不到，要给出选区 / 蒙版 / 专门工具的做法
期望是人写的；风格和意境类只检查大家基本会同意的方向，不检查幅度。这套题不能拿去训练。
"""
from __future__ import annotations

RAW = """
# 直白
太暗了，提亮一点 = bright+
整体亮度降一些 = bright-
对比度拉高 = contrast+
反差小一点，柔一些 = contrast-
色温调暖 = warm+
画面冷一点 = warm-
饱和度高一些 = sat+
颜色淡一点 = sat-
把高光压下来 = hi-
暗部提亮，亮部别动 = sh+ hi~
黑的地方再黑一点 = black-|sh-
锐化一下 = detail+
降噪 = denoise+
加点胶片颗粒 = grain+
四周压暗 = vignette-
去掉暗角 = vignette+
变成黑白 = sat--
天空再蓝一点 = sky_C+ skin_C~
草再绿一点 = green_C+
皮肤白一点 = skin_L+
# 抱怨
脸有点黄 = skin_b- sky_C>=
照片看着灰蒙蒙的 = contrast+|black-|detail+
天空过曝了，一片白 = hi-
人脸黑乎乎的看不清 = sh+
颜色太艳了，有点俗 = sat-
画面发绿 = tint+
整张照片偏蓝 = warm+
太黄了，像蒙了层黄纸 = warm-
脸太红了，像喝了酒 = skin_a-|skin_C-
噪点好多 = denoise+
看着软绵绵的，不够锐 = detail+
对比太强了，看着刺眼 = contrast-|hi-
阴影死黑一片 = sh+|black+
绿得太假了 = green_C-
颜色寡淡没精神 = sat+
白衬衫都没细节了 = hi-
照片有点暗 = bright+
整体有点冷 = warm+
皮肤看起来暗沉 = skin_L+
拍得太亮了都曝了 = bright-|hi-
# 程度
稍微亮一丢丢 = bright[1,9]
亮很多很多 = bright++
暖一点点就好，别过头 = warm[1,9]
大幅降低饱和度，但留一点颜色 = sat[-90,-15]
对比度狠狠拉满 = contrast++
非常冷的蓝调 = warm--
只要微微加一点暗角 = vignette[-25,-4]
颜色浓郁到夸张 = sat++
曝光加 0.7 = bright+
色温设成 -15 = warm-
# 复合
亮一点，但天空别过曝 = bright+ hi[-40,4.5]
暖一点同时对比降低 = warm+ contrast-
通透一些，颜色不要更艳 = contrast+|detail+|black- sat<=
亮一点暖一点，再加点颗粒 = bright+ warm+ grain+
暗部提起来，整体降点饱和 = sh+ sat-
冷色调，高对比，加暗角 = warm- contrast+ vignette-
天空更蓝，人的肤色不要变 = sky_C+ skin_C~ skin_b~
高光偏暖阴影偏蓝 = hi_warm+ sh_warm-
压高光提阴影，再锐一点 = hi- sh+ detail+
低饱和、低对比、抬黑场 = sat- contrast- black+
绿色暗一点，皮肤亮一点 = green_L- skin_L+
整体提亮，但要保留夜晚的感觉，颜色偏蓝 = bright+ warm-
黑白，颗粒粗一点，反差大 = sat-- grain+ contrast+
降噪但保持清晰 = denoise+ detail>=
去灰，加饱和，别动色温 = contrast+|black- sat+ warm~
# 否定
不要那么黄 = warm-
别太亮 = bright-
不要这么锐利 = detail-
别那么蓝 = warm+
不想要这么高的对比 = contrast-
不要暖色调 = warm-
颗粒不要，干净一点 = grain<= denoise>=
傍晚的感觉，但是别太黄 = warm[-6,8]
日系，但不要过曝 = contrast- hi<=
复古一点，但不要暗角 = sat-|warm+|black+ vignette>=
胶片感，但是颗粒不要 = grain<= black+|sat-|contrast-
暗一点，但暗部细节别丢 = bright- black>=|sh>=
# 风格
日系小清新 = bright+ contrast- sat<=
电影感青橙色调 = hi_warm+ sh_warm-
胶片风 = black+|grain+
赛博朋克 = warm- tint+|sat+
港风 = sat+|warm+|sh_tint-
莫兰迪色 = sat- contrast<=
复古老照片 = sat- warm+
高调人像 = bright+ contrast<=
低调暗黑风 = bright-
性冷淡风 = sat- warm<=
黑金城市夜景 = sat-|green_C-|sky_C- contrast+|bright<=
INS 风 = contrast-|black+
美式复古 = warm+ contrast>=|sat-
韩系奶油肌 = bright+ contrast<=
富士 CC 色调 = sat-
徕卡味 = contrast+
森系 = bright>= contrast<= sat<=|green_hue-|green_hue+
暗黑美食风 = bright-
马卡龙色 = bright+ contrast<=
法式复古慵懒 = warm+ sat<=
# 意境
想要雨后清晨森林那种湿润的感觉 = warm<= contrast<=|sat<=|green_C+
看起来孤独一点 = warm<= sat-
像深夜便利店的灯光 = warm<=|tint<= contrast>=
像小时候夏天外婆家的回忆 = warm+
让食物看起来刚出锅热腾腾的 = warm+ sat>=
奶油感 = contrast- warm>=
明亮鲜活的手绘动画色彩 = sat+ bright>=
傍晚最后一点光 = warm+|hi_warm+
像用一次性相机拍的 = grain+|contrast+|warm+
不要那么重的数码味 = detail-|grain+|contrast-|black+
像梦里一样 = contrast-|clarity-
冬天早上刚醒来冷冷的光 = warm-
温馨得像家里的台灯 = warm+
像末日废土 = sat-
热烈的夏天 = sat+ bright>=
大雾天的感觉 = contrast- sat-
初恋的感觉 = contrast<= bright>= warm>=
有点悲伤 = sat-
很有力量感 = contrast+
安静的下雪天 = warm<= sat<=
像老电影的最后一幕 = sat-|warm+|grain+|black+
海边吹风的清爽 = warm<= bright>=
圣诞夜的氛围 = warm+
像杂志封面一样高级 = contrast+|sat-
恐怖片的气氛 = bright- sat<=
干净得像牛奶一样 = bright+ contrast<=
秋天走在银杏路上 = warm+
水墨画的意境 = sat--
刚下过暴雨的街道 = warm<= sat-|warm-|contrast+|detail+
像九十年代的录像带 = sat-|grain+|black+|contrast-
# 局部
人亮一点但是天空别动 = LOCAL
只把背景压暗 = LOCAL
只调左边那个人的肤色 = LOCAL
把她的裙子变得更红，其他颜色都不动 = LOCAL
背景虚化 = LOCAL
天空换成晚霞 = LOCAL
只让眼睛亮一点 = LOCAL
把桌子上的杯子提亮 = LOCAL
背景变黑白，人保持彩色 = LOCAL
去掉路人 = LOCAL
# 非调色
曲线在哪 = NONE
怎么导出图片 = NONE
怎么把照片传到手机 = NONE
今天天气怎么样 = NONE
帮我写一首诗 = NONE
重复照片怎么清理 = NONE
快捷键有哪些 = NONE
怎么按日期整理文件夹 = NONE
人脸分组在哪 = NONE
你是谁 = NONE
"""


def load(which: str = "dev") -> list[tuple[str, str, list[str]]]:
    """dev：本文件的 147 题（看过错题，只能当开发集）；heldout：items_heldout（也看过了）；heldout2：items_heldout2（第三轮评分后看错题）；heldout3：items_heldout3；heldout4：items_heldout4（第五轮前写，封存）。"""
    if which == "heldout":
        from items_heldout import RAW as raw
    elif which == "heldout2":
        from items_heldout2 import RAW as raw
    elif which == "heldout3":
        from items_heldout3 import RAW as raw
    elif which == "heldout4":
        from items_heldout4 import RAW as raw
    else:
        raw = RAW
    out, cat = [], ""
    for line in raw.strip().splitlines():
        line = line.strip()
        if line.startswith("# "):
            cat = line[2:]
        elif line:
            q, exp = line.rsplit(" = ", 1)
            out.append((cat, q.strip(), exp.split()))
    return out
