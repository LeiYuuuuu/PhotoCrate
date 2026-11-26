"""第二套留出题：2026-11-25 由没看过训练数据程序的人独立编写，最后评分之前不看逐题结果。写法和 items.py 一样，不能拿去训练。"""
RAW = """
# 直白
帮我把整张图弄亮堂些 = bright+
曝光往下拉一点 = bright-
加点反差，让它立体起来 = contrast+
明暗差距缩小一些 = contrast-
白平衡往黄那边挪挪 = warm+
白平衡推到蓝那头去一点 = warm-
颜色弄得再鲜亮一些 = sat+
把色彩收敛点 = sat-
最亮的那几块往下压压 = hi-
捞一捞暗处的细节 = sh+|black+
暗的地方压实，沉下去 = black-|sh-
毛发的纹理弄清楚点 = detail+
加点柔光，朦一些 = detail-|contrast-
磨掉那些麻麻的杂点 = denoise+
来点老胶卷那种沙沙的颗粒 = grain+
给照片加一圈暗边 = vignette-
镜头暗角帮我消掉 = vignette+
把彩色去光，只留黑白灰 = sat--
天要蓝得再浓一些 = sky_C+
脸弄白净点 = skin_L+
# 抱怨
生日蛋糕那张黑得就剩几根蜡烛了 = bright+|sh+
怎么拍出来跟没开灯似的 = bright+|sh+
地下车库里拍的，啥都瞅不见 = bright+|sh+
背着太阳拍的，脸成了一块炭 = sh+|skin_L+|bright+
屋里的合影暗沉沉的，人都像没睡醒 = bright+|sh+|skin_L+
曝光不足啊这张 = bright+
我妈戴着帽子，帽檐底下整张脸都是黑影 = sh+|skin_L+|bright+
黑猫趴在沙发上就剩俩眼珠子 = sh+|black+|bright+
海边那几张亮得睁不开眼 = bright-|hi-
闪光灯一打，脸白得跟纸一样 = hi-|skin_L-|bright-
婚纱上的蕾丝花边全没了，就一团白 = hi-|bright-
明明是晚上拍的灯笼，怎么跟大中午似的 = bright-
云彩那一块死白死白的 = hi-
灯泡边上晕了一大圈白 = hi-|bright-
对面的楼从窗户里看就是块白板 = hi-
手机屏幕上的字都被光吃掉了 = hi-|bright-
黑西装的褶子一道都没有，像个剪影 = sh+|black+|bright+
树荫底下的人全陷进黑里去了 = sh+|black+|bright+
大太阳底下拍的，一半惨白一半漆黑 = contrast-|hi-|sh+
光影硬邦邦的 = contrast-|sh+|hi-|clarity-
整张照片平得像张贴纸 = contrast+|black-|detail+
一层一层的山全混在一起，分不出远近 = contrast+|black-|detail+
这黑白照咋既没黑也没白，净是灰 = contrast+|black-|hi+
隔着高铁玻璃拍的，蒙了吧唧的 = contrast+|black-|detail+
跟镜头上哈了口气一样 = contrast+|black-|detail+
饭馆里拍的菜全黄不拉几的 = warm-
白床单都成米黄的了 = warm-
灯一照，我家墙跟刷了橘子汁似的 = warm-
雪地拍出来怎么蓝汪汪的 = warm+
医生的白大褂都泛着蓝 = warm+
阴天给闺女拍的，冷得像冰柜里拿出来的 = warm+
红烧肉看着跟冻过一样，没一点热乎气 = warm+|sat+
超市灯管底下，人人脸上一股绿气 = tint+|skin_a+
白衬衣上怎么透着菜色的绿 = tint+
水泥地都拍成紫的了 = tint-|warm+
演出灯光害的，人脸紫不溜秋 = tint-|skin_a-|warm+|skin_C-
花坛里的花红得跟塑料做的一样 = sat-
这配色也太扎眼了吧，看两秒就累 = sat-
橘子拍得像荧光笔涂的 = sat-
糖葫芦看着一点都不红 = sat+|warm+
彩虹淡得快找不着了 = sat+|contrast+|detail+
好好一桌菜拍得像兑了水 = sat+|contrast+|warm+
颜色像洗了几十水的旧被面 = sat+|contrast+
毛衣的针脚全看不出来 = detail+
菜单上的字发虚，认不清 = detail+|contrast+
跟近视眼没戴眼镜看的一样 = detail+
边上一圈亮线，跟描过似的 = detail-
树枝像刀刻出来的，扎得慌 = detail-|contrast-
皮肤磨得像塑料模特，一点质感都没了 = detail+|grain+
放大一看全是麻点 = denoise+
拍星星那张，天上跟撒了把沙子一样 = denoise+
暗的地方花花绿绿的小点点 = denoise+
粗糙得像砂纸，全是颗粒 = denoise+|detail-
四个边角像被烟熏过 = vignette+
中间亮周围一圈黑，像从管子里往外瞧 = vignette+
谁家的天是这个色啊，灰了吧唧的 = sky_C+|hi-|contrast+|sky_L-|sat+
这天蓝得像贴上去的 = sky_C-|sat-
草坪荧光绿，跟足球场的假草皮一样 = green_C-|sat-
树叶子拍得发黑，闷闷的 = green_L+|bright+|sh+
竹子蔫了吧唧的，一点都不绿 = green_C+|sat+|green_hue+
宝宝的小脸跟黄疸似的 = skin_b-
脸蛋红得像猴屁股 = skin_a-|skin_C-
我拍出来跟刚从煤矿下班一样黑 = skin_L+|bright+|sh+
新娘子脸煞白，没有一点血色 = skin_a+|skin_C+|warm+|skin_L-
胳膊的颜色死灰死灰的 = skin_C+|skin_a+|skin_L+|warm+
# 程度
亮度加一丁点就够 = bright[1,9]
亮到快要发光的程度 = bright++
稍微暗那么一丝 = bright[-9,-1]
压得特别暗，暗到只剩轮廓 = bright--
微微偏暖，几乎看不出来的那种 = warm[0.3,6]
暖到像守着火炉，越暖越好 = warm++
冷色稍微带一点点就行 = warm[-9,-0.8]
冷到骨子里，蓝得厉害 = warm--
颜色鲜一点点，不用多 = sat[2,20]
饱和直接拉到爆 = sat++
颜色减掉一半左右 = sat[-75,-25]
对比稍稍往回收一点点 = contrast[-20,-1.5]
反差弄得特别特别弱，软趴趴的 = contrast--
暗角淡淡一层就好 = vignette[-25,-4]
暗角狠一点，四周快全黑 = vignette[-100,-28]
颗粒要粗要重，跟老报纸一样 = grain[28,100]
降噪轻轻来一下 = denoise[4,40]
对比度加 25 = contrast+
阴影提 40 = sh+
曝光往上加三分之一档 = bright[1,9]
# 复合
亮堂一点，颜色也鲜一点 = bright+ sat+
暗下来一些，顺便冷一点 = bright- warm-
人脸提亮点，整体别变黄 = skin_L+ warm<=
太亮的收一收，太暗的捞一捞 = hi- sh+
反差加大，颜色不动 = contrast+ sat[-8,8]
去雾去灰，但别把天弄得太蓝 = contrast+|black-|detail+ sky_C[-100,15]
颜色淡些，反差小些，再偏一点点青 = sat- contrast- warm-|tint-
夜市的照片提亮，但黑的地方还得是黑的 = bright+ black[-10,2]
锐一点，也干净一点，别有噪点 = detail+ denoise+
绿叶子淡点，皮肤粉点 = green_C- skin_a+|skin_C+
黑白，四角压暗，颗粒明显点 = sat-- vignette- grain+
黑白，但要亮亮堂堂的 = sat-- bright+
黄黄的灯光留着，就是提亮一点 = bright+ warm>=
提亮，加暖，再弄软一点 = bright+ warm+ detail-|contrast-
压暗，反差拉大，颜色减掉一些 = bright- contrast+ sat-
刺眼的亮处收一下，颜色保持原样 = hi- sat[-8,8] warm~
去黄去灰，再锐一点 = warm- contrast+|black- detail+
脸白一点亮一点，可别泛红 = skin_L+ skin_a[-30,2]
天更蓝，云更立体 = sky_C+ contrast+|detail+|hi-
红叶更红，天也更蓝 = sat+ sky_C+
稍微亮点，去去噪点，颜色也加点 = bright+ denoise+ sat+
冷调，暗一点，颗粒加上 = warm- bright- grain+
暗部提起来，但别冒噪点 = sh+ denoise>=
整体往粉色走，再亮一点 = tint+ bright+
亮部偏冷，暗部偏暖 = hi_warm- sh_warm+
暗部染点紫，亮的地方别动 = sh_tint+ hi_warm~
拿铁的奶泡别过曝，咖啡颜色浓一点 = hi[-40,2.5] sat+|contrast+|warm+|black-|sh-
雪要白一点，天再蓝一点 = bright+|hi+ sky_C+
暗角去掉，提亮，颜色别变 = vignette+ bright+ sat[-8,8]
肤色暖一点，后面的草别那么艳 = skin_b+|warm+|skin_C+|skin_a+ green_C-
反差降下来，但要保持清晰 = contrast- detail>=
整体暗一档，灯笼的暖色留住 = bright- warm>=
复古色调，人脸再亮一点 = warm+|sat-|black+ skin_L+
电影感，暗一点，再撒点颗粒 = bright- grain+
日系那种，再带点暖 = bright+ warm+
# 否定
别这么亮晃晃的 = bright-|hi-
别把人拍得那么黑 = skin_L+|bright+|sh+
不要阴沉沉的 = bright+|sat+|warm+
别这么花里胡哨 = sat-
别发蓝 = warm+
不要带紫色 = tint-|warm+
不要灰扑扑 = contrast+|black-|detail+|sat+
不想要麻麻赖赖的噪点 = denoise+
别让草那么荧光 = green_C-|sat-
天别那么死白 = hi-|sky_C+
黑裙子别糊成一片 = sh+|black+|bright+
脸别那么蜡黄 = skin_b-
老胶卷的味道，但别发灰发白 = grain+|warm+|contrast+|sat- black[-10,1.5]
港片味，但脸不要发红 = sat+|warm+|contrast+|sh_tint- skin_a[-30,4]
清清冷冷的，但别太暗 = warm- bright>=
暖和一点，但别橙得像烤糊了 = warm[0.8,9]
怀旧一些，但别脏兮兮黑乎乎 = warm+|sat-|black+|grain+ bright[-4,26]
高级一点，可别弄成黑白了 = sat-|contrast+|black+|hi- sat[-70,15]
梦幻一点，但别糊得看不清五官 = contrast-|detail-|black+|tint+|bright+ detail[-55,100]
黑白的，但黑的地方别死 = sat-- black>=|sh>=
清新点，别白惨惨没颜色 = bright+|green_C+|sat+|contrast- hi[-40,7] sat[-12,80]
电影感，别弄得青不拉几 = contrast+|hi-|vignette-|hi_warm+|sat-|bright-|black+ sh_warm[-1.5,40] warm>=
暗角不要，颗粒也不要，就提亮点 = vignette>= grain<= bright+
赛博味道要有，但别蓝过头 = tint+|sat+|contrast+ warm[-7,8]
颜色浓郁点，但皮肤别跟着变 = sat+ skin_C[-10,10]
# 风格
古典油画质感 = sat+|contrast+|clarity+|warm+|bright-
伦勃朗那种光 = contrast+|bright-|vignette-
王家卫 = sat+|sh_tint-|tint-|warm+|contrast+
新海诚的天空 = sat+|sky_C+
宫崎骏动画里的夏天 = sat+|green_C+|sky_C+|bright+
黑白新闻照 = sat-- contrast>=
蓝调时刻 = warm-
日式居酒屋 = warm+
蒸汽朋克 = warm+
冷白皮 = skin_L+|bright+ skin_b<=
古风汉服，淡雅 = sat-|contrast-|bright+ sat<=
国潮 = sat+|contrast+
德系镜头的浓郁感 = contrast+|sat+|black-
蓝晒法做出来的样子 = warm-
棕褐色的旧相片 = warm+ sat-
蒸汽波 = tint+|sat+|warm-
淘宝白底图那种干净 = bright+|hi+|contrast+
西部片 = warm+
诺兰电影的冷硬 = warm-|sat- contrast>=
傻瓜机直闪 = contrast+|bright+|hi+|sat+
# 意境
像泡在温泉里 = warm+|contrast- warm>=
清早菜市场的烟火气 = warm+|sat+
像刚哭过一场 = sat-|warm-|contrast- sat<=
过年回家的热闹 = warm+|sat+ warm>=
高原上那种透亮的空气 = contrast+|detail+|sky_C+|black-|bright+
梅雨季墙角发霉的味道 = sat-|bright-|warm-|tint-
深秋的第一场霜 = warm-|sat- warm<=
加班到凌晨三点 = bright-|sat-|warm-
灶台边的炊烟 = warm+|contrast- warm>=
刚切开的西瓜那么爽 = sat+|bright+
暴风雨要来了 = bright-|contrast+|warm-|sat- bright<=
在太空里飘着 = warm-|bright-|contrast+ warm<=
老图书馆里的午后阳光 = warm+|hi_warm+
压在抽屉底下忘了好多年的照片 = sat-|black+|contrast-|warm+
新生儿睡着的柔软 = contrast-|detail-|bright+
拳击赛前的更衣室 = contrast+|bright-|sat-
沙漠落日 = warm+
结冰的湖面 = warm-
暑假最后一天的傍晚 = warm+|hi_warm+
牙膏广告那么清爽 = bright+|warm- warm<=
鬼屋里头 = bright-|sat-|tint- bright<=
热可可上漂着的棉花糖 = warm+|contrast-|bright+ warm>=
庙里香火缭绕 = warm+|contrast- warm>=
爷爷的黑胶唱片 = warm+|sat-|grain+|black+
百米冲刺撞线那一下 = contrast+|sat+|detail+
一个人的海 = sat-|warm- warm<=
花瓣飘下来那一刻的温柔 = tint+|bright+|contrast-|warm+ contrast<=
竹林听雨 = warm-|sat-|green_C+|tint- warm<=
铁匠铺里打铁 = warm+|contrast+ warm>=
荷塘月色 = warm-|bright- warm<=
# 局部
新娘的捧花单独调粉一点 = LOCAL
后面站着的那个大叔帮我P掉 = LOCAL
就让蛋糕亮，别的地方暗下去 = LOCAL
牙齿弄白一点 = LOCAL
脸上那颗痘痘去了 = LOCAL
只留玫瑰是红的，别处全变黑白 = LOCAL
水面上那块反光擦掉 = LOCAL
窗帘换个颜色 = LOCAL
左下角的日期水印弄没 = LOCAL
只让孩子的衣服鲜艳点，脸保持不动 = LOCAL
单把路面压暗，山和树都不碰 = LOCAL
给她两边脸画上腮红 = LOCAL
把猫抠出来放到雪地上 = LOCAL
# 非调色
上个月拍的照片怎么找不着了 = NONE
拼图功能在哪个菜单 = NONE
拍摄时间错了，能改日期吗 = NONE
帮我翻译一句英文 = NONE
这软件要不要钱 = NONE
怎么打印出来贴墙上 = NONE
能把这个文件夹设成私密吗 = NONE
晚饭吃啥好 = NONE
RAW 格式你认不认 = NONE
我刚误删了一张，怎么弄回来 = NONE
一次最多能导入多少张 = NONE
哈哈你真逗 = NONE
"""
