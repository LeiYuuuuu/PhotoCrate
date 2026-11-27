"""第四套留出题：2026-11-27 由没看过训练数据程序的人独立编写，最后评分之前不看逐题结果。写法和 items.py 一样，不能拿去训练。"""
RAW = """
# 直白
曝光往上加一点 = bright+
帮我把图调暗点 = bright-
对比度加一些 = contrast+
对比度往下拉一拉 = contrast-
色调往暖了调 = warm+
来点冷色调 = warm-
颜色再鲜艳些 = sat+
饱合度降低点 = sat-
亮部压一压 = hi-
阴影那块拉亮 = sh+
清晰度加上去 = detail+
加点颗粒，要粗一点的那种 = grain+
加个暗角 = vignette-
饱和度直接拉到零 = sat--
往洋红偏一点 = tint+
色调往绿偏一些 = tint-
高光提一提 = hi+
黑位抬高一点 = black+
肤色红润一点 = skin_a+|skin_C+
帮我去下噪 = denoise+
# 抱怨
这张夜景拍出来全是噪点，跟撒了沙子似的 = denoise+
室内开灯拍的，整个都黄黄的 = warm-
白平衡不对，人脸发青 = skin_a+|skin_b+|tint+|warm+
拍的菜颜色好淡，一点食欲都没有 = sat+
我家黑猫拍出来黑成一团，看不出毛 = sh+|black+
证件照脸拍得好黑 = skin_L+|bright+
天是灰白的，一点都不蓝 = sky_C+|sky_b-
逆光拍的，人都成剪影了 = sh+|bright+
窗户那边亮成一片白 = hi-
脑门上的油光太亮了 = hi-|skin_L-
这张整个偏紫，看着怪怪的 = tint-
草坪颜色发黄，不够绿 = green_C+|green_hue+|tint-
网店商品图颜色比实物艳太多了 = sat-
拍出来雾蒙蒙的，跟镜头没擦一样 = contrast+|black-|detail+
明明是白天拍的，暗得跟晚上一样，无语 = bright+
拍的雪是灰色的，不白 = bright+|hi+
晚霞拍出来颜色淡了好多，没现场红 = sat+|warm+
阴天拍的，看着好压抑 = bright+|sat+
宝宝的小脸看着蜡黄蜡黄的 = skin_b-
锐化过头了，边缘一圈白边 = detail-
脸上的颗粒感好重 = denoise+|clarity-
黑裙子拍成灰的了 = black-|sh-
一点黑色都没有，发灰 = black-|contrast+
颜色浓得辣眼睛 = sat-
整个人红通通的，像过敏了 = skin_a-|tint-|skin_C-
夜景路灯那块全爆了 = hi-
蓝天蓝得发假，跟P的一样 = sky_C-
树叶绿得像荧光笔 = green_C-
冷冰冰的，一点人情味都没有 = warm+
整张都橘了，暖过头 = warm-
太平了，没有一点立体感 = contrast+|clarity+|detail+
脸太亮了，一点细节都没有 = hi-|skin_L-|bright-
蛋糕拍得有点发蓝，看着不好吃 = warm+
办公室日光灯下拍的，青青的 = warm+|tint+
夜景拍得太亮了，一点不像晚上 = bright-
暗部全是红红绿绿的彩色噪点 = denoise+
糊糊的，跟近视眼看东西一样 = detail+
反差太大了，人脸半边是黑的 = contrast-|sh+
颜色发闷，不通透 = contrast+|black-|detail+|sat+
头发黑黢黢的一坨 = sh+|black+
黄昏拍的居然是蓝蓝的 = warm+
白墙咋拍得这么黄 = warm-
狗狗的白毛白成一片，没层次 = hi-
暖光灯下皮肤橙橙的 = skin_b-|warm-
画面闷闷的，颜色都不跳 = sat+
太亮太白了，颜色都被冲淡了 = bright-|hi-|sat+
傍晚拍人，脸全在阴影里 = sh+|skin_L+
拍的月亮就是个白点，看不到纹理 = hi-
灰暗灰暗的，没生气 = bright+|sat+
绿植看着蔫蔫的 = green_C+|green_L+
脸好苍白，嘴唇都没血色 = skin_C+|skin_a+|sat+
这张忒亮了，亮瞎眼 = bright-|hi-
城市夜空拍出来紫红紫红的 = tint-|sat-
暗角太重了，四个角黑乎乎的 = vignette+
这片子太硬了，看着生硬 = contrast-|clarity-|detail-
皮肤灰灰的，没有气色 = skin_C+|skin_L+|skin_a+
拍的海不够蓝 = sky_C+|sky_b-|sat+
室内暗乎乎的，啥都看不清 = bright+|sh+
暗部那一块发绿 = sh_tint+|tint+
黑不黑白不白的，看着很平 = contrast+
# 程度
稍稍暗一点点就行 = bright[-9,-1]
狠狠地提亮 = bright++
冷一丢丢就行 = warm[-9,-0.8]
对比度来一点点，别太猛 = contrast[1,15]
饱和度往上拉满 = sat++
颜色收敛一点点，别太浓 = sat[-35,-2]
曝光减 1 档 = bright--
色温 +20 = warm+
饱和度 -100 = sat--
对比度 +30 = contrast+
暗角拉到最重 = vignette--
加一点点锐化，别太多 = detail[2,45]
暖得夸张一点 = warm++
阴影微微提一点 = sh[0.5,6]
高光大幅往下压 = hi--
颗粒感轻轻一层就好 = grain[2,40]
冷到发蓝那种程度 = warm--
稍微去点噪，别抹成塑料 = denoise[1,60]
亮度提一档 = bright++
黑白但别那么彻底，留一丝丝颜色 = sat[-95,-30]
EV 加个 0.3 = bright[1,9]
对比度降很多，几乎平平的 = contrast--
清晰度拉满 = detail++
非常非常暗，接近全黑 = bright--
阴影狠狠往上提 = sh++
# 复合
提亮一点，再加点饱和 = bright+ sat+
暗一点冷一点 = bright- warm-
对比加强，暗角也加上 = contrast+ vignette-
降点饱和，加点颗粒 = sat- grain+
高光压下去，暗部也压一压 = hi- sh-
人脸提亮，天空蓝一点 = skin_L+ sky_C+|sky_b-
美食照：暖一点、鲜一点、锐一点 = warm+ sat+ detail+
夜景降噪，顺便压一下高光 = denoise+ hi-
黑白，再加个暗角 = sat-- vignette-
草地绿一点，天空蓝一点 = green_C+ sky_C+|sky_b-
皮肤去黄再提亮 = skin_b- skin_L+
加对比但别让暗部死黑 = contrast+ sh>=|black>=
色温往暖，色调往品红 = warm+ tint+
偏青绿的色调，饱和度低一点 = tint- sat-
去掉颗粒，加点锐度 = grain<= detail+
提亮，再加点暗角 = bright+ vignette-
暖色调，但别太艳 = warm+ sat<=
降饱和、抬黑位、加点暖 = sat- black+ warm+
阴影里加点青色，整体饱和降一点 = sh_warm-|sh_tint- sat-
亮一点，同时把噪点去掉 = bright+ denoise+
对比低一点，颜色淡一点，整体亮一点 = contrast- sat- bright+
天空暗下来一些，蓝得更深 = sky_L- sky_C+|sky_b-
狗狗照片：提亮，加清晰度 = bright+ detail+
证件照：脸亮一点，对比别太大 = skin_L+ contrast<=
压高光，再暖一点 = hi- warm+
冷调，降饱和，加颗粒 = warm- sat- grain+
去雾，再暖一点 = contrast+|black-|detail+ warm+
亮部压一压，暗部提一提，颜色鲜一点 = hi- sh+ sat+
暗一点，对比强一点 = bright- contrast+
绿色往黄绿偏，整体饱和降一点 = green_hue- sat-|green_C-
稍微提亮，锐化一下，别加颗粒 = bright+ detail+ grain<=
加暗角，加颗粒，整体暖一点 = vignette- grain+ warm+
高光压下来，但别变灰 = hi- contrast>=|black-
皮肤红润一点，整体别变红 = skin_a+|skin_C+ tint<=
夜景：压暗，冷一点，降噪 = bright- warm- denoise+
# 否定
别整这么暗，看不清 = bright+
别这么冷冰冰的 = warm+
颜色别这么艳 = sat-
别灰不溜秋的 = contrast+|black-|sat+
别这么绿 = tint+|green_C-
不要偏红 = tint-|skin_a-
皮肤别这么黄 = skin_b-
不要这么亮堂堂的，暗一点有氛围 = bright-
别糊成这样 = detail+
天空别这么白 = hi-|sky_C+|sky_L-
别那么平淡，要有点反差 = contrast+
不要过曝，宁可暗一点 = bright-|hi-
别闷闷的，透亮点 = contrast+|bright+|sat+|detail+
不要太暖，现在已经暖过头了 = warm-
不要这种死白的脸，要有血色 = skin_C+|skin_a+|skin_L-
别黑白的，颜色再多点 = sat+
不要那么阴沉，要阳光一点 = bright+|warm+
暗部不要死黑 = sh+|black+
别那么扎眼睛 = contrast-|hi-|bright-|sat-
不要那种锐化过度的感觉，柔和点 = detail-|contrast-
夜景不要那么亮，但灯别爆 = bright- hi<=
不要暖黄的，要白一点的光 = warm-
不要那么鲜艳，但也别灰掉 = sat- contrast>=
天空别那么蓝，蓝得假 = sky_C-
不想要绿油油的草 = green_C-
# 风格
王家卫电影那种色调 = sat+|contrast+|warm+|tint-
拍立得风格 = contrast-|black+|warm+
柯达金200的味道 = warm+
LOMO风 = vignette-
北欧冷淡风 = warm<= sat-
黑白纪实风 = sat-- contrast>=
糖水片 = bright+
冷白皮 = skin_L+ skin_b<=
过期胶片的感觉 = black+|grain+|contrast-
蒸汽波风格 = tint+|sat+|warm-
HDR 效果 = detail+|sh+
高级灰 = sat-
黑白高反差 = sat-- contrast+
清冷风 = warm-
奶茶色调 = warm+ sat<=
新海诚风 = sat+|sky_C+ bright>=
日落金色调 = warm+|hi_warm+
德味 = contrast+|sat+|detail+
极简白 = bright+ sat<=
夏日汽水风 = bright+|sat+ warm<=
# 意境
像站在冰川上 = warm-
夏天午后太阳很晒 = bright+|warm+
像一个人在雨夜等末班车 = warm-|bright-|sat-
围着篝火的那种暖 = warm+
清晨山谷里起了薄雾 = contrast-|black+
像在抽屉里放了很多年的老照片 = sat-|warm+|black+|contrast-
很压抑很沉重 = bright-|sat-
像在水底下看 = warm-|tint-
像童话书里的插画 = sat+|bright+
深秋的萧瑟 = sat-
霓虹灯下的街头，颜色要炸 = sat+
像午夜医院的走廊 = warm-|tint-|sat- warm<=
春天花开那种明媚 = bright+ sat>=
很治愈很温柔 = bright+|warm+ contrast<=
像沙漠里的热浪 = warm+
冷冷的科技感 = warm-
放学后黄昏的教室 = warm+
很怀旧 = sat-|warm+|grain+|black+
夜里的海又深又暗 = bright- warm<=
北极的极夜 = warm- bright<=
过年喜庆的感觉 = sat+|warm+
很燃很热血 = contrast+|sat+
下午在咖啡馆发呆 = warm+
暴风雨来之前那种阴沉 = bright-|sat- warm<=
寺庙里静悄悄的禅意 = sat-|contrast-
甜甜的粉色少女感 = tint+|skin_a+
像隔着一层毛玻璃看过去 = contrast-|clarity-|detail-
昏暗的老酒吧 = bright- warm>=
冷峻的城市建筑 = warm<= contrast+
像旧报纸一样 = sat- warm>=
# 局部
只把天空压暗一点，地面别动 = LOCAL
把脸上的痘痘去掉 = LOCAL
牙齿帮我弄白一点 = LOCAL
窗外太亮了，只压窗外那块 = LOCAL
把背景里的电线P掉 = LOCAL
证件照背景换成白底 = LOCAL
只给猫眼睛加锐化 = LOCAL
前面的人亮一点，后面的楼暗一点 = LOCAL
把图上的水印去掉 = LOCAL
只把左下角那块暗的提亮 = LOCAL
把商品抠出来放到纯色背景上 = LOCAL
只让盘子里的菜更鲜艳，桌布别动 = LOCAL
把脸P瘦一点 = LOCAL
# 非调色
撤销在那里 = NONE
照片怎么批量重命名 = NONE
在哪看照片是在哪拍的 = NONE
帮我查下明天去上海的火车票 = NONE
修坏了怎么恢复原图 = NONE
怎么删照片 = NONE
隐藏相册在哪 = NONE
讲个笑话 = NONE
这软件要钱吗 = NONE
怎么新建一个相册 = NONE
能用文字搜照片吗，怎么搜 = NONE
界面能换成英文吗 = NONE
"""
